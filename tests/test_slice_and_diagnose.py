"""Boundary unit test suite for src/slice_and_diagnose.py.

Covers all mandatory v1.1 protocol invariants before running eval:
1. ANSI / carriage-return / backspace cleaning + embedded Build Scan prefix stripping
   while preserving exact 1-based raw_line_no.
2. Out-of-bounds slice interval validation.
3. Summary tail exclusion vs real error-line extraction.
4. Narrow masking preserves JDK 8 vs JDK 17 and 'git' vs '/bin/javadoc' (contrasted
   against a Drain-style wide numerical mask).
5. Strict distinction between 'no_candidates_in_fail' and 'empty_after_filter' (no silent fallback).
6. Exact Top-1 reselection condition (last_cand_in_ref=False leaves M1 identical to M0).
7. Decoupled Step 1 (candidate extractor miss -> 'none_captured', Step 2 -> 'n_a') vs
   Step 2 (captured gold dropped by reference -> 'all_dropped' / 'partial_dropped').
8. Unverifiable cases recorded as '无法确认' without entering hit/miss classes.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from slice_and_diagnose import (  # noqa: E402
    CandidateError,
    GoldEvidence,
    LogicalLine,
    clean_raw_line_segments,
    diagnose_invocation,
    extract_candidates,
    extract_slice_lines,
    is_error_line,
    normalize_error_line,
    score_two_step,
)


def _drain_wide_numeric_mask(text: str) -> str:
    """Reference counterexample mimicking Drain's generic numeric wildcard rule."""
    return re.sub(r"\b\d+(?:\.\d+)*\b", "<*>", text)


def test_clean_segments_strips_ansi_preserves_cr_and_build_scan_message() -> None:
    raw = (
        b"\x1b[32m<=============> 100% EXECUTING [10m 57s]\x1b[0m\r"
        b"> IDLE> IDLEBuild scan background action failed.\r"
        b"BUILD SUCCESSFUL in 11m 3s\n"
    )
    segs = clean_raw_line_segments(raw)
    assert "Build scan background action failed." in segs
    assert "BUILD SUCCESSFUL in 11m 3s" in segs


def test_clean_segments_handles_backspaces() -> None:
    raw = b"ERROR: JAVX\bA_HOME is not set"
    assert clean_raw_line_segments(raw) == ["ERROR: JAVA_HOME is not set"]


def test_extract_slice_lines_preserves_exact_1based_raw_line_numbers(tmp_path: Path) -> None:
    sample = tmp_path / "sample.out"
    sample.write_bytes(
        b"line1 noise\n"
        b"line2 cmd\n"
        b"Execution failed for task ':buildSrc:compileJava'.\n"
        b"> Could not find tools.jar.\n"
        b"line5 next prompt\n"
    )
    lines = extract_slice_lines(sample, 3, 4)
    assert [(x.raw_line_no, x.text) for x in lines] == [
        (3, "Execution failed for task ':buildSrc:compileJava'."),
        (4, "> Could not find tools.jar."),
    ]
    with pytest.raises(ValueError):
        extract_slice_lines(sample, 0, 2)
    with pytest.raises(ValueError):
        extract_slice_lines(sample, 4, 3)
    with pytest.raises(ValueError):
        extract_slice_lines(sample, 1, 6)


def test_error_line_excludes_summary_shells_and_keeps_real_errors() -> None:
    assert not is_error_line("BUILD FAILED in 6m 1s")
    assert not is_error_line("FAILURE: Build failed with an exception.")
    assert not is_error_line("> Run with --stacktrace option to get the stack trace.")
    assert not is_error_line("A build scan was not published as you have not authenticated with server 'ge.spring.io'.")

    assert is_error_line("ERROR: JAVA_HOME is not set and no 'java' command could be found in your PATH.")
    assert is_error_line("Execution failed for task ':checkstyleNohttp'.")
    assert is_error_line("> Could not find tools.jar. Please check that /usr/lib/jvm/java-8/jre contains a valid JDK.")
    assert is_error_line("e: No class roots are found in the JDK path: /usr/lib64/jvm/java-1.8.0/jre")
    assert is_error_line("ImageBannerTests > printBannerWhenShouldPrintAllColors() FAILED")
    assert is_error_line("Build scan background action failed.")
    assert is_error_line("Gradle build daemon disappeared unexpectedly (it may have been killed or may have crashed)")


def test_narrow_mask_preserves_jdk_versions_and_command_names_unlike_wide_drain_mask() -> None:
    jdk8 = "Execution failed: unsupported JDK 8 in /home/student1/spring-boot-2.6.12 after 12.4 s"
    jdk17 = "Execution failed: unsupported JDK 17 in /home/student2/spring-boot-2.6.12 after 3.1 s"
    # Wide numeric masking falsely collapses JDK 8 and JDK 17!
    assert _drain_wide_numeric_mask("unsupported JDK 8") == _drain_wide_numeric_mask("unsupported JDK 17")
    # Narrow masking MUST distinguish versions while normalizing home dir and duration
    n8 = normalize_error_line(jdk8)
    n17 = normalize_error_line(jdk17)
    assert n8 != n17
    assert "JDK 8" in n8 and "JDK 17" in n17
    assert "/home/student1/" not in n8 and "/home/student2/" not in n17

    git_err = "org.gradle.process.internal.ExecException: A problem occurred starting process 'command 'git''"
    javadoc_err = "Caused by: org.gradle.process.internal.ExecException: A problem occurred starting process 'command '/usr/lib/jvm/java-11-openjdk-amd64/bin/javadoc''"
    assert normalize_error_line(git_err) != normalize_error_line(javadoc_err)


def test_diagnose_distinguishes_no_candidates_vs_empty_after_filter() -> None:
    empty_diag = diagnose_invocation([], {"Build scan background action failed."})
    assert empty_diag.m0_status == "no_candidates_in_fail"
    assert empty_diag.m1_status == "no_candidates_in_fail"
    assert empty_diag.last_cand_in_ref is False

    only_noise = [
        CandidateError(10, "Build scan background action failed.", normalize_error_line("Build scan background action failed.")),
    ]
    ref = {normalize_error_line("Build scan background action failed.")}
    filtered_diag = diagnose_invocation(only_noise, ref)
    assert filtered_diag.m0_status == "selected"
    assert filtered_diag.m1_status == "empty_after_filter"
    assert filtered_diag.m1_candidate is None
    assert filtered_diag.last_cand_in_ref is True


def test_diagnose_only_reselects_when_last_candidate_matches_reference() -> None:
    noise_txt = "Build scan background action failed."
    real_txt = "ERROR: JAVA_HOME is not set"
    cands = extract_candidates([LogicalLine(10, noise_txt), LogicalLine(20, real_txt)])
    ref = {normalize_error_line(noise_txt)}
    diag = diagnose_invocation(cands, ref)
    assert diag.last_cand_in_ref is False
    assert diag.filtered_count == 1
    assert diag.m0_candidate is not None and diag.m0_candidate.raw_line_no == 20
    assert diag.m1_candidate is not None and diag.m1_candidate.raw_line_no == 20


def test_two_step_scoring_decouples_step1_extractor_miss_from_step2_ref_drop() -> None:
    # Case A: gold line L50 was NEVER captured into C_fail -> Step 1 none_captured, Step 2 n_a!
    noise_txt = "Build scan background action failed."
    shell_txt = "> Javadoc generation failed."
    cands = extract_candidates([LogicalLine(60, shell_txt), LogicalLine(70, noise_txt)])
    ref = {normalize_error_line(noise_txt)}
    diag = diagnose_invocation(cands, ref)
    gold_missed = GoldEvidence("T1", "javadoc", "missing javadoc binary", True, frozenset({50}), "root line missed by extractor")
    sc_missed = score_two_step(diag, gold_missed, cands, ref)
    assert sc_missed.outcome_class == "同错"
    assert sc_missed.gold_in_candidates == "none_captured"
    assert sc_missed.gold_dropped_by_ref == "n_a"
    assert sc_missed.filtered_noise_lines == 1

    # Case B: gold line L60 WAS captured, then dropped by ref -> Step 1 all_captured, Step 2 all_dropped!
    ref_bad = {normalize_error_line(shell_txt), normalize_error_line(noise_txt)}
    diag_bad = diagnose_invocation(cands, ref_bad)
    gold_dropped = GoldEvidence("T2", "javadoc", "javadoc failed", True, frozenset({60}), "captured then dropped by ref")
    sc_dropped = score_two_step(diag_bad, gold_dropped, cands, ref_bad)
    assert sc_dropped.gold_in_candidates == "all_captured"
    assert sc_dropped.gold_dropped_by_ref == "all_dropped"
    assert diag_bad.m1_status == "empty_after_filter"


def test_two_step_scoring_handles_wrong_to_right_and_unverifiable() -> None:
    real_txt = "> Could not find tools.jar. Please check that /usr/lib/jvm/java-8/jre contains a valid JDK."
    noise_txt = "Caused by: java.io.IOException: error=2, No such file or directory"
    cands = extract_candidates([LogicalLine(4978, real_txt), LogicalLine(5015, noise_txt)])
    ref = {normalize_error_line(noise_txt)}
    diag = diagnose_invocation(cands, ref)

    gold_ok = GoldEvidence("T3", "jdk_jre", "JRE lacks tools.jar", True, frozenset({4978}), "direct tools.jar line")
    sc_ok = score_two_step(diag, gold_ok, cands, ref)
    assert sc_ok.outcome_class == "错→对"
    assert sc_ok.gold_in_candidates == "all_captured"
    assert sc_ok.gold_dropped_by_ref == "none_dropped"
    assert sc_ok.filtered_noise_lines == 1

    gold_unv = GoldEvidence("T4", "daemon_disappeared", "unverified_beyond_symptom", False, frozenset(), "no OOM proof")
    sc_unv = score_two_step(diag, gold_unv, cands, ref)
    assert sc_unv.outcome_class == "无法确认"
    assert sc_unv.gold_in_candidates == "n_a_unverifiable"
    assert sc_unv.gold_dropped_by_ref == "n_a"
