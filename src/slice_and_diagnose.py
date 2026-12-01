"""Core single-build log cleaning, narrow masking, M0/M1 diagnosis, and two-step scoring.

Implements all protocol contracts defined in docs/slicing_and_matching_protocol.md
(v1.1, frozen at Gate G2).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class LogicalLine:
    """One cleaned logical segment paired with its original 1-based physical line number."""

    raw_line_no: int
    text: str


@dataclass(frozen=True)
class CandidateError:
    """One candidate error line extracted from a single build invocation."""

    raw_line_no: int
    raw_text: str
    normalized: str


@dataclass(frozen=True)
class DiagnosisResult:
    """Outputs of M0 (unfiltered last candidate) and M1 (reference-filtered last candidate)."""

    c_fail_count: int
    c_remain_count: int
    filtered_count: int
    last_cand_in_ref: bool
    m0_status: str  # "selected" | "no_candidates_in_fail"
    m0_candidate: CandidateError | None
    m1_status: str  # "selected" | "no_candidates_in_fail" | "empty_after_filter"
    m1_candidate: CandidateError | None


@dataclass(frozen=True)
class GoldEvidence:
    """Manually locked blind reference evidence for one eval failure invocation."""

    case_id: str
    symptom_category: str
    verified_root_cause: str
    verifiable: bool
    gold_raw_lines: frozenset[int]
    evidence_note: str


@dataclass(frozen=True)
class TwoStepScore:
    """Orthogonal outcome classification + decoupled Step 1 (capture) & Step 2 (ref drop)."""

    outcome_class: str  # "错→对" | "对→错" | "同对" | "同错" | "无法确认"
    gold_in_candidates: str  # "all_captured" | "partial_captured" | "none_captured" | "n_a_unverifiable"
    gold_dropped_by_ref: str  # "none_dropped" | "partial_dropped" | "all_dropped" | "n_a"
    filtered_noise_lines: int  # non-gold candidate lines filtered out by S_succ
    m0_hit_gold: bool | None
    m1_hit_gold: bool | None


# --- Protocol v1.1 §1: ANSI escape stripping & Build Scan prefix truncation ---

_ANSI_ESCAPE_RE = re.compile(
    r"\x1b(?:"
    r"\[[0-?]*[ -/]*[@-~]"  # CSI sequences
    r"|\][^\x07\x1b]*(?:\x07|\x1b\\)"  # OSC sequences (BEL or ST terminated)
    r")"
)
_BUILD_SCAN_MARKER = "Build scan background action failed."


# --- Protocol v1.1 §2: Shared candidate error extraction patterns ---

_EXCLUDED_TAIL_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^BUILD (?:FAILED|SUCCESSFUL) in\b"),
    re.compile(r"^\* Try:$"),
    re.compile(r"^> Run with --"),
    re.compile(r"^\* Get more help at https://help\.gradle\.org\b"),
    re.compile(
        r"^FAILURE: Build (?:failed with an exception\.|completed with \d+ failures?\.)"
    ),
    re.compile(
        r"^A build scan was not published as you have not authenticated with server 'ge\.spring\.io'\."
    ),
    re.compile(
        r"^For more information, please see https://gradle\.com/help/gradle-authenticating-with-gradle-enterprise\."
    ),
)

_INCLUDED_ERROR_PATTERNS: tuple[re.Pattern[str], ...] = (
    # Wrapper / top-level error
    re.compile(r"^ERROR:\s"),
    # Gradle task failure summary and reason lines
    re.compile(r"^Execution failed for task\b"),
    re.compile(r"^A problem occurred evaluating\b"),
    re.compile(
        r"^> (?:"
        r"Could not"
        r"|Javadoc generation failed"
        r"|A failure occurred"
        r"|Compilation error"
        r"|There were failing tests"
        r"|Process '"
        r"|java\.lang\."
        r"|A build operation failed"
        r")"
    ),
    # Compiler & JUnit test-level specific error lines
    re.compile(r"^e:\s"),
    re.compile(r"^\S+ > .+ FAILED$"),
    re.compile(r"^(?:java|org|javax|net)\.[A-Za-z0-9_.$]+(?:Exception|Error)(?::|\s+at\s)"),
    # Build scan & exception chain
    re.compile(r"^Build scan background action failed\."),
    re.compile(r"^Caused by:\s"),
    # Gradle daemon failure
    re.compile(r"^Gradle build daemon disappeared"),
)


# --- Protocol v1.1 §3: Frozen narrow masking patterns (applied strictly in order) ---

_HOME_DIR_RE = re.compile(r"/(?:home|Users)/[A-Za-z0-9._-]+/")
_TIMESTAMP_RE = re.compile(
    r"\b(?:\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?|\d{2}:\d{2}:\d{2}(?:\.\d+)?)\b"
)
_DURATION_RE = re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|secs?|s|m\s+\d+s)\b")
_PID_COLON_RE = re.compile(r"\bpid:\s*\d+")
_DAEMON_PID_RE = re.compile(r"\bdaemon-\d+\b")
_HEX_ADDR_RE = re.compile(r"\b0x[0-9a-fA-F]+\b")


def _apply_backspaces(segment: str) -> str:
    """Resolve \b backspace characters within one logical segment."""
    buf: list[str] = []
    for ch in segment:
        if ch == "\b":
            if buf:
                buf.pop()
        else:
            buf.append(ch)
    return "".join(buf)


def clean_raw_line_segments(raw_line: bytes) -> list[str]:
    """Strip ANSI escape sequences, split on carriage returns, apply backspaces,
    and strip any Gradle progress-bar prefix glued before
    'Build scan background action failed.'.

    Returns non-empty stripped logical segments in left-to-right order.
    See docs/slicing_and_matching_protocol.md §1.
    """
    text = raw_line.decode("utf-8", errors="replace")

    # 1. Strip ANSI CSI/OSC escape sequences.
    text = _ANSI_ESCAPE_RE.sub("", text)

    # 2. Truncate glued Gradle progress-bar prefix before first Build Scan marker.
    marker_idx = text.find(_BUILD_SCAN_MARKER)
    if marker_idx != -1:
        text = text[marker_idx:]

    # 3. Defensively split on carriage returns and apply backspaces per segment.
    segments: list[str] = []
    for part in text.split("\r"):
        cleaned = _apply_backspaces(part).strip()
        if cleaned:
            segments.append(cleaned)
    return segments


def extract_slice_lines(
    raw_path: Path, start_raw_line: int, end_raw_line: int
) -> list[LogicalLine]:
    """Read raw_path lines in the 1-based closed interval [start_raw_line, end_raw_line]
    and return cleaned LogicalLine items preserving exact 1-based raw_line_no.

    Raise ValueError if start_raw_line < 1, end_raw_line < start_raw_line, or
    end_raw_line exceeds the file's line count.
    """
    if start_raw_line < 1:
        raise ValueError(f"start_raw_line must be >= 1, got {start_raw_line}")
    if end_raw_line < start_raw_line:
        raise ValueError(
            f"end_raw_line ({end_raw_line}) must be >= start_raw_line ({start_raw_line})"
        )

    raw_lines = Path(raw_path).read_bytes().splitlines()
    if end_raw_line > len(raw_lines):
        raise ValueError(
            f"end_raw_line ({end_raw_line}) exceeds file line count ({len(raw_lines)})"
        )

    logical_lines: list[LogicalLine] = []
    for raw_line_no in range(start_raw_line, end_raw_line + 1):
        for seg in clean_raw_line_segments(raw_lines[raw_line_no - 1]):
            logical_lines.append(LogicalLine(raw_line_no=raw_line_no, text=seg))
    return logical_lines


def is_error_line(text: str) -> bool:
    """Decide whether a cleaned logical line enters the shared candidate error sequence.

    Must exclude pure summary/guide tail lines (e.g., 'BUILD FAILED in ...',
    '* Try:', '> Run with --stacktrace...', 'FAILURE: Build ...',
    'A build scan was not published...') and match the frozen Gradle/wrapper
    error patterns in docs/slicing_and_matching_protocol.md §2.
    """
    stripped = text.strip()
    if not stripped:
        return False

    for pat in _EXCLUDED_TAIL_PATTERNS:
        if pat.search(stripped):
            return False

    return any(pat.search(stripped) for pat in _INCLUDED_ERROR_PATTERNS)


def normalize_error_line(text: str) -> str:
    """Apply the frozen narrow masking rule in docs/slicing_and_matching_protocol.md §3.

    Masks ONLY non-diagnostic machine noise (user home path prefixes, timestamps,
    pure durations, temporary PIDs, hex addresses, collapsed whitespace).
    MUST preserve version numbers (e.g., JDK 8 vs JDK 17), tool/command names
    (e.g., 'git' vs 'javadoc'), Gradle task names, exception classes, and exit codes.
    """
    normalized = _HOME_DIR_RE.sub("/<HOME>/", text)
    normalized = _TIMESTAMP_RE.sub("<TS>", normalized)
    normalized = _DURATION_RE.sub("<DUR>", normalized)
    normalized = _PID_COLON_RE.sub("pid: <PID>", normalized)
    normalized = _DAEMON_PID_RE.sub("daemon-<PID>", normalized)
    normalized = _HEX_ADDR_RE.sub("<HEX>", normalized)
    return " ".join(normalized.split())


def extract_candidates(lines: list[LogicalLine]) -> list[CandidateError]:
    """Filter lines with is_error_line() and attach normalize_error_line() templates."""
    ordered = sorted(lines, key=lambda ln: ln.raw_line_no)
    return [
        CandidateError(
            raw_line_no=line.raw_line_no,
            raw_text=line.text,
            normalized=normalize_error_line(line.text),
        )
        for line in ordered
        if is_error_line(line.text)
    ]


def diagnose_invocation(
    fail_cands: list[CandidateError], ref_templates: set[str]
) -> DiagnosisResult:
    """Run M0 (unfiltered last candidate) and M1 (filtered by ref_templates).

    Must strictly distinguish:
      - m0_status / m1_status == 'no_candidates_in_fail' when fail_cands is empty;
      - m1_status == 'empty_after_filter' when fail_cands is non-empty but every
        candidate matches ref_templates (NEVER silently fall back to M0);
      - last_cand_in_ref == True iff fail_cands is non-empty and
        fail_cands[-1].normalized in ref_templates.
    """
    c_fail_count = len(fail_cands)
    if c_fail_count == 0:
        return DiagnosisResult(
            c_fail_count=0,
            c_remain_count=0,
            filtered_count=0,
            last_cand_in_ref=False,
            m0_status="no_candidates_in_fail",
            m0_candidate=None,
            m1_status="no_candidates_in_fail",
            m1_candidate=None,
        )

    c_remain = [c for c in fail_cands if c.normalized not in ref_templates]
    c_remain_count = len(c_remain)
    filtered_count = c_fail_count - c_remain_count
    last_cand_in_ref = fail_cands[-1].normalized in ref_templates

    m0_candidate = fail_cands[-1]
    if c_remain_count == 0:
        m1_status = "empty_after_filter"
        m1_candidate: CandidateError | None = None
    else:
        m1_status = "selected"
        m1_candidate = c_remain[-1]

    return DiagnosisResult(
        c_fail_count=c_fail_count,
        c_remain_count=c_remain_count,
        filtered_count=filtered_count,
        last_cand_in_ref=last_cand_in_ref,
        m0_status="selected",
        m0_candidate=m0_candidate,
        m1_status=m1_status,
        m1_candidate=m1_candidate,
    )


def score_two_step(
    diag: DiagnosisResult,
    gold: GoldEvidence,
    fail_cands: list[CandidateError],
    ref_templates: set[str],
) -> TwoStepScore:
    """Compute orthogonal outcome_class plus decoupled Step 1 / Step 2 evidence status.

    Step 1 (gold_in_candidates):
      How much of gold.gold_raw_lines entered fail_cands:
      'all_captured' | 'partial_captured' | 'none_captured' | 'n_a_unverifiable'.
    Step 2 (gold_dropped_by_ref):
      Computed ONLY over gold lines that entered fail_cands (captured_gold):
      if not gold.verifiable or not captured_gold -> 'n_a';
      else compare captured_gold lines whose normalized template is in ref_templates:
      'none_dropped' | 'partial_dropped' | 'all_dropped'.
    filtered_noise_lines:
      Count of candidates in fail_cands whose raw_line_no is NOT in gold.gold_raw_lines
      and whose normalized template IS in ref_templates.
    """
    effective_gold_lines = gold.gold_raw_lines if gold.verifiable else frozenset()
    filtered_noise_lines = sum(
        1
        for c in fail_cands
        if c.normalized in ref_templates and c.raw_line_no not in effective_gold_lines
    )

    if not gold.verifiable:
        return TwoStepScore(
            outcome_class="无法确认",
            gold_in_candidates="n_a_unverifiable",
            gold_dropped_by_ref="n_a",
            filtered_noise_lines=filtered_noise_lines,
            m0_hit_gold=None,
            m1_hit_gold=None,
        )

    # Step 1: how much of gold.gold_raw_lines entered fail_cands.
    cand_line_nos = {c.raw_line_no for c in fail_cands}
    captured_gold_lines = gold.gold_raw_lines & cand_line_nos
    if not gold.gold_raw_lines or not captured_gold_lines:
        gold_in_candidates = "none_captured"
    elif len(captured_gold_lines) == len(gold.gold_raw_lines):
        gold_in_candidates = "all_captured"
    else:
        gold_in_candidates = "partial_captured"

    # Step 2: among captured gold candidates, how many were dropped by ref_templates.
    captured_gold_cands = [
        c for c in fail_cands if c.raw_line_no in gold.gold_raw_lines
    ]
    if not captured_gold_cands:
        gold_dropped_by_ref = "n_a"
    else:
        dropped_gold_cands = [
            c for c in captured_gold_cands if c.normalized in ref_templates
        ]
        if not dropped_gold_cands:
            gold_dropped_by_ref = "none_dropped"
        elif len(dropped_gold_cands) == len(captured_gold_cands):
            gold_dropped_by_ref = "all_dropped"
        else:
            gold_dropped_by_ref = "partial_dropped"

    # Orthogonal outcome classification.
    if diag.m0_status == "no_candidates_in_fail" or diag.m0_candidate is None:
        return TwoStepScore(
            outcome_class="无法确认",
            gold_in_candidates=gold_in_candidates,
            gold_dropped_by_ref=gold_dropped_by_ref,
            filtered_noise_lines=filtered_noise_lines,
            m0_hit_gold=None,
            m1_hit_gold=None,
        )

    m0_hit_gold = diag.m0_candidate.raw_line_no in gold.gold_raw_lines
    m1_hit_gold = (
        diag.m1_candidate is not None
        and diag.m1_candidate.raw_line_no in gold.gold_raw_lines
    )

    if not m0_hit_gold and m1_hit_gold:
        outcome_class = "错→对"
    elif m0_hit_gold and not m1_hit_gold:
        outcome_class = "对→错"
    elif m0_hit_gold and m1_hit_gold:
        outcome_class = "同对"
    else:
        outcome_class = "同错"

    return TwoStepScore(
        outcome_class=outcome_class,
        gold_in_candidates=gold_in_candidates,
        gold_dropped_by_ref=gold_dropped_by_ref,
        filtered_noise_lines=filtered_noise_lines,
        m0_hit_gold=m0_hit_gold,
        m1_hit_gold=m1_hit_gold,
    )
