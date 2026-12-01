"""Self-contained replay engine for the P1 v1.2 retrospective full-corpus audit.

Enforces the standalone SHA-256 freeze lock in data/v1_2/freeze_receipt.json
(covering data/v1_2/references.json, data/v1_2/curated_invocations.jsonl,
docs/slicing_and_matching_protocol.md, and the core
src/slice_and_diagnose.py module) with zero runtime dependency on archived v1.1 files.
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = ROOT / "data" / "raw" / "extracted" / "Artifacts"
RAW_CORPUS = ARTIFACTS / "2023-Intervention" / "Log file and Recording-2023"
V1_2_DIR = ROOT / "data" / "v1_2"

SRC_DIR = ROOT / "src"
SCRIPTS_DIR = Path(__file__).resolve().parent
for _path in (SRC_DIR, SCRIPTS_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from review_episode_inventory import failure_signature, gradle_evidence, plain, scan_outcomes  # noqa: E402
from slice_and_diagnose import (  # noqa: E402
    GoldEvidence,
    LogicalLine,
    clean_raw_line_segments,
    diagnose_invocation,
    extract_candidates,
    score_two_step,
)

METHODS = ("m0", "m1", "before_status", "exact_ref")


@dataclass(frozen=True)
class Case:
    case_id: str
    original_case_id: str
    start: int
    end: int
    status_line: int
    status: str
    signature: str
    symptom: str
    lines: tuple[int, ...]
    note: str
    evidence_origin: str


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_v1_2_locks(root: Path = ROOT) -> dict:
    """Verify the self-contained v1.2 SHA-256 freeze receipt before evaluation."""
    receipt_path = root / "data" / "v1_2" / "freeze_receipt.json"
    if not receipt_path.exists():
        raise SystemExit(f"v1.2 freeze lock missing: {receipt_path}")
    receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
    for rel, expected in receipt["sha256"].items():
        target = root / rel
        if not target.exists():
            raise SystemExit(f"v1.2 locked file missing: {rel}")
        actual = sha256_file(target)
        if actual != expected:
            raise SystemExit(f"v1.2 SHA-256 mismatch for {rel}: expected {expected}, got {actual}")
    return receipt


def recording_key(path: Path) -> tuple[str, str]:
    return path.parts[-5], path.parts[-3]


def candidates_at(raw: list[bytes], start: int, end: int):
    return extract_candidates([
        LogicalLine(number, text)
        for number in range(start, end + 1)
        for text in clean_raw_line_segments(raw[number - 1])
    ])


def load_references(recordings: dict[tuple[str, str], Path]) -> list[dict]:
    refs_raw = json.loads((V1_2_DIR / "references.json").read_text(encoding="utf-8"))
    refs = []
    for item in refs_raw:
        ref = {
            "ref_id": item["ref_id"],
            "participant": item["participant"],
            "os": item["os"],
            "start": int(item["start"]),
            "end": int(item["end"]),
            "version_line": int(item["version_line"]),
        }
        path = recordings[(ref["participant"], ref["os"])]
        raw = path.read_bytes().splitlines()
        start, end = ref["start"], ref["end"]
        fragments = [plain(line) for line in raw[start - 1:end]]
        assert sum("BUILD SUCCESSFUL in" in line for line in fragments) == 1, ref
        assert any(line == "233 actionable tasks: 233 executed" for line in fragments), ref
        assert not any("BUILD FAILED" in line for line in fragments), ref
        assert not any(
            line.startswith("> Task") and line.endswith((" UP-TO-DATE", " FROM-CACHE", " SKIPPED"))
            for line in fragments
        ), ref
        version, _ = gradle_evidence(raw, ref["version_line"], ref["version_line"])
        assert version == "7.5.1", ref
        ref["gradle_version"] = version
        ref["rel_path"] = path.relative_to(ARTIFACTS).as_posix()
        ref["success_line"] = next(
            n for n in range(start, end + 1) if "BUILD SUCCESSFUL in" in fragments[n - start]
        )
        candidates = candidates_at(raw, start, end)
        ref["templates"] = {candidate.normalized for candidate in candidates}
        ref["texts"] = {candidate.raw_text for candidate in candidates}
        refs.append(ref)
    return refs


def load_curated_invocations() -> tuple[dict[tuple[str, str], list[dict]], set[str]]:
    by_recording: dict[tuple[str, str], list[dict]] = defaultdict(list)
    lineage_ids: set[str] = set()
    for line in (V1_2_DIR / "curated_invocations.jsonl").read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        entry = json.loads(line)
        by_recording[(entry["participant"], entry["os"])].append(entry)
        if entry["split"] == "eval" and entry["original_case_id"]:
            lineage_ids.add(entry["original_case_id"])
    return by_recording, lineage_ids


def audit_cases(
    raw: list[bytes],
    events,
    curated_entries: list[dict],
    participant: str,
    os_name: str,
) -> list[Case]:
    by_line = {event.line: event for event in events}
    cases: list[Case] = []
    for entry in curated_entries:
        start, end = int(entry["start"]), int(entry["end"])
        status_line = int(entry["status_line"])
        marks = [e for e in events if start < e.line <= end]
        if entry["evidence_origin"] == "reviewed_raw_outcome":
            event = by_line[status_line]
            assert event.command_kind == "default" and event.start == start, entry
            assert event.status == entry["expected_status"] and start < event.line <= end, entry
        else:
            assert len(marks) == 1 and marks[0].line == status_line, entry
            event = marks[0]
            assert event.status == entry["expected_status"], entry
        cases.append(Case(
            case_id=entry["case_id"],
            original_case_id=entry["original_case_id"],
            start=start,
            end=end,
            status_line=event.line,
            status=event.status,
            signature=failure_signature(raw, event, start),
            symptom=entry["symptom"],
            lines=tuple(int(x) for x in entry["evidence_raw_lines"]),
            note=entry["evidence_note"],
            evidence_origin=entry["evidence_origin"],
        ))

    reserved_signatures = {case.signature for case in cases}
    for event in events:
        if event.command_kind != "default" or event.status not in {"wrapper_error", "daemon_crash"}:
            continue
        if event.subtype in reserved_signatures:
            continue
        case_id = f"R12-{participant}-{os_name}-{event.subtype}"
        cases.append(Case(
            case_id=case_id,
            original_case_id="",
            start=event.start,
            end=event.end,
            status_line=event.line,
            status=event.status,
            signature=event.subtype,
            symptom=event.subtype,
            lines=(event.line,),
            note="取原始录制中的明确失败提示。",
            evidence_origin="raw_outcome_marker",
        ))
        reserved_signatures.add(event.subtype)
    return sorted(cases, key=lambda case: case.start)


def inventory_rows(raw, events, cases, ref_lines, common):
    accepted = {case.status_line: case for case in cases}
    first_by_signature = {case.signature: case for case in reversed(cases)}
    for event in events:
        chosen = accepted.get(event.line)
        if chosen:
            disposition = "dev_probe" if chosen.case_id.startswith("DEV-") else "included"
            signature, related = chosen.signature, chosen.case_id
        elif event.status == "build_successful":
            disposition = "reference" if event.line in ref_lines else "success"
            signature, related = "", ref_lines.get(event.line, "")
        elif event.command_kind == "default":
            signature = failure_signature(raw, event, event.start)
            prior = first_by_signature.get(signature)
            disposition = "same_signature_retry" if prior and prior.start < event.start else "requires_review"
            related = prior.case_id if prior else ""
        else:
            disposition = "variant_or_unresolved_boundary"
            signature, related = event.subtype, ""
        yield {
            **common,
            "status_raw_line": event.line,
            "status": event.status,
            "command_kind": event.command_kind,
            "start_raw_line": chosen.start if chosen else event.start,
            "end_raw_line": chosen.end if chosen else event.end,
            "fault_signature": signature,
            "disposition": disposition,
            "related_id": related,
        }


def score_case(raw, case, ref, common):
    assert case.lines and all(case.start < line <= case.end and plain(raw[line - 1]) for line in case.lines), case
    candidates = candidates_at(raw, case.start, case.end)
    diagnosis = diagnose_invocation(candidates, ref["templates"])
    evidence = GoldEvidence(
        case.case_id, case.symptom, "", True, frozenset(case.lines), case.note,
    )
    score = score_two_step(diagnosis, evidence, candidates, ref["templates"])
    before_status = next((
        c for c in reversed(candidates)
        if case.status != "build_failed" or c.raw_line_no < case.status_line
    ), None)
    exact_ref = next((c for c in reversed(candidates) if c.raw_text not in ref["texts"]), None)
    selections = (diagnosis.m0_candidate, diagnosis.m1_candidate, before_status, exact_ref)
    if case.status == "wrapper_error":
        version, version_line, match = "not_started", "", "not_applicable"
    else:
        version, version_line = gradle_evidence(raw, case.start, case.end)
        if version in {"unconfirmed", "conflicting"}:
            match = version
        else:
            match = "same" if version == ref["gradle_version"] else "different"
    row = {
        "case_id": case.case_id,
        "original_case_id": case.original_case_id,
        **common,
        "start_raw_line": case.start,
        "end_raw_line": case.end,
        "status_raw_line": case.status_line,
        "status": case.status,
        "fault_signature": case.signature,
        "symptom": case.symptom,
        "evidence_origin": case.evidence_origin,
        "evidence_raw_lines": ";".join(map(str, case.lines)),
        "evidence_text": " | ".join(plain(raw[line - 1]) for line in case.lines),
        "evidence_note": case.note,
        "ref_id": ref["ref_id"],
        "ref_participant": ref["participant"],
        "gradle_version": version,
        "gradle_version_raw_line": version_line,
        "ref_gradle_version": ref["gradle_version"],
        "gradle_version_match": match,
        "step1": score.gold_in_candidates,
        "step2": score.gold_dropped_by_ref,
        "filtered_non_evidence": score.filtered_noise_lines,
        "filtered_after_build_failed": sum(
            case.status == "build_failed" and c.raw_line_no > case.status_line and c.normalized in ref["templates"]
            for c in candidates
        ),
        "m0_status": diagnosis.m0_status,
        "m1_status": diagnosis.m1_status,
    }
    for method, selected in zip(METHODS, selections, strict=True):
        row[f"{method}_line"] = selected.raw_line_no if selected else ""
        row[f"{method}_text"] = selected.raw_text if selected else ""
        row[f"{method}_hit"] = bool(selected and selected.raw_line_no in evidence.gold_raw_lines)
    return row


def summarize(rows: list[dict]) -> dict:
    return {
        "n": len(rows),
        "hits": {method: sum(row[f"{method}_hit"] for row in rows) for method in METHODS},
        "m1_improved": sum(not row["m0_hit"] and row["m1_hit"] for row in rows),
        "m1_regressed": sum(row["m0_hit"] and not row["m1_hit"] for row in rows),
        "step1": dict(Counter(row["step1"] for row in rows)),
        "step2": dict(Counter(row["step2"] for row in rows)),
        "by_gradle_match": dict(Counter(row["gradle_version_match"] for row in rows)),
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def run(out: Path) -> None:
    receipt = verify_v1_2_locks()
    recordings = {recording_key(path): path for path in sorted(RAW_CORPUS.glob("*/java/*/script/pj2-*.out"))}
    assert len(recordings) == 66
    curated_by_rec, expected_lineage = load_curated_invocations()
    refs = load_references(recordings)

    inventory, results, hashes = [], [], []
    for (participant, os_name), path in recordings.items():
        raw_bytes = path.read_bytes()
        raw = raw_bytes.splitlines()
        common = {"participant": participant, "os": os_name, "rel_path": path.relative_to(ARTIFACTS).as_posix()}
        hashes.append(f"{hashlib.sha256(raw_bytes).hexdigest()}  {common['rel_path']}")
        events = scan_outcomes(raw)
        cases = audit_cases(raw, events, curated_by_rec[(participant, os_name)], participant, os_name)
        ref_lines = {ref["success_line"]: ref["ref_id"] for ref in refs if ref["rel_path"] == common["rel_path"]}
        inventory.extend(inventory_rows(raw, events, cases, ref_lines, common))
        reference = next(ref for ref in refs if ref["os"] == os_name and ref["participant"] != participant)
        results.extend(
            score_case(raw, case, reference, common) for case in cases if not case.case_id.startswith("DEV-")
        )

    assert len({row["case_id"] for row in results}) == len(results)
    assert {row["original_case_id"] for row in results if row["original_case_id"]} == expected_lineage
    unresolved = [row for row in inventory if row["disposition"] == "requires_review"]
    if unresolved:
        raise ValueError(f"Unresolved default-command failures: {unresolved}")

    summary = {
        "evaluation": "retrospective_v1_2",
        "recordings_scanned": len(recordings),
        "participants_scored": len({row["participant"] for row in results}),
        "marked_outcomes": dict(Counter(row["disposition"] for row in inventory)),
        "reference_selection": [
            {**{k: v for k, v in ref.items() if k not in {"templates", "texts"}}, "template_count": len(ref["templates"])}
            for ref in refs
        ],
        "v1_2_freeze_sha256": receipt["sha256"],
        "core_sha256": sha256_file(ROOT / "src" / "slice_and_diagnose.py"),
        "all_reviewed": summarize(results),
        "original_case_lineage": summarize([row for row in results if row["original_case_id"]]),
        "wrapper_startup": summarize([row for row in results if row["status"] == "wrapper_error"]),
        "gradle_process": summarize([row for row in results if row["status"] != "wrapper_error"]),
        "gradle_process_excluding_known_version_mismatch": summarize([
            row for row in results if row["status"] != "wrapper_error" and row["gradle_version_match"] != "different"
        ]),
        "gradle_process_confirmed_same_version": summarize([
            row for row in results if row["gradle_version_match"] == "same"
        ]),
        "filtered_non_evidence": sum(row["filtered_non_evidence"] for row in results),
        "filtered_after_build_failed": sum(row["filtered_after_build_failed"] for row in results),
    }
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "outcome_inventory.csv", inventory)
    write_csv(out / "per_invocation_ledger.csv", results)
    (out / "source_recordings.sha256").write_bytes(("\n".join(hashes) + "\n").encode("utf-8"))
    (out / "summary_matrix.json").write_bytes((json.dumps(summary, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
    print(json.dumps(summary["all_reviewed"], ensure_ascii=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "results")
    run(parser.parse_args().out)
