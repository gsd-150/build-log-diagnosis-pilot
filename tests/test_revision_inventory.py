"""Regression checks for the v1.2 terminal outcome inventory and self-contained freeze lock."""

import hashlib
import json
from pathlib import Path
import sys

import pytest


SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from review_episode_inventory import command_kind, failure_signature, gradle_evidence, scan_outcomes
from run_revision_eval import verify_v1_2_locks


def test_wrapper_failure_before_success_is_counted_without_build_failed_marker():
    prompt = b"pj2@instance-ubuntu-java:~/spring-boot-2.6.12$ "
    raw = [
        prompt + b"./gradlew build",
        b"ERROR: JAVA_HOME is not set and no 'java' command could be found in your PATH.",
        b"Please set the JAVA_HOME variable in your environment to match the",
        prompt + b"./gradlew build",
        b"\x1b[32mBUILD SUCCESSFUL\x1b[0m in 3s",
    ]
    failure, success = scan_outcomes(raw)
    assert (failure.start, failure.line, failure.end, failure.status) == (1, 2, 3, "wrapper_error")
    assert (success.start, success.line, success.command_kind) == (4, 5, "default")
    assert failure_signature(raw, failure, failure.start) == "java_home_unset"


def test_shell_insert_and_variant_are_distinguished():
    prompt = b"pj2@instance-opensuse-java:~/spring-boot-2.6.12> "
    echoed = b".gradlew build" + b"\x08" * len("gradlew build") + b"\x1b[1@/"
    assert command_kind(prompt + echoed) == "default"
    assert command_kind(prompt + b"./gradlew build --info") != "default"


def test_daemon_summary_and_explicit_gradle_version():
    raw = [
        b"./gradlew build",
        b"Welcome to Gradle 7.5.1!",
        b"<=======> Gradle build daemon disappeared unexpectedly",
        b"FAILURE: Build failed with an exception.",
        b"Gradle build daemon disappeared unexpectedly (it may have been killed or may have crashed)",
    ]
    [failure] = scan_outcomes(raw)
    assert (failure.start, failure.line, failure.status) == (1, 5, "daemon_crash")
    assert gradle_evidence(raw, 1, 5) == ("7.5.1", "2")
    assert gradle_evidence(raw, 3, 5) == ("unconfirmed", "")


def test_self_contained_v1_2_freeze_lock_verifies_and_detects_tamper(tmp_path: Path):
    # 1. Real project freeze lock passes without referencing v1.1 files
    receipt = verify_v1_2_locks()
    assert set(receipt["sha256"]) == {
        "data/v1_2/references.json",
        "data/v1_2/curated_invocations.jsonl",
        "docs/slicing_and_matching_protocol.md",
        "src/slice_and_diagnose.py",
    }

    # 2. Tampering with a single locked file triggers SystemExit
    fake_root = tmp_path / "proj"
    (fake_root / "data" / "v1_2").mkdir(parents=True)
    locked_file = fake_root / "data" / "v1_2" / "references.json"
    locked_file.write_text("[]\n", encoding="utf-8")
    good_hash = hashlib.sha256(locked_file.read_bytes()).hexdigest()
    (fake_root / "data" / "v1_2" / "freeze_receipt.json").write_text(
        json.dumps({"sha256": {"data/v1_2/references.json": good_hash}}),
        encoding="utf-8",
    )
    assert verify_v1_2_locks(fake_root)["sha256"]["data/v1_2/references.json"] == good_hash

    locked_file.write_text("[1]\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        verify_v1_2_locks(fake_root)
