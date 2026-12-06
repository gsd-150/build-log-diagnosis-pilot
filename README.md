# Open-Source Build-Log Diagnosis and Evidence Accounting

**Study Period:** Nov 2026 – Dec 2026 (initial protocol and 30-case blind evaluation in Nov 2026; `v1.2` full-corpus retrospective audit and self-contained SHA-256 freeze finalized Dec 2026)

Failed Gradle builds frequently emit trailing build-scan tips, stack-trace boilerplate, and follow-on environment errors after `BUILD FAILED`, obscuring diagnostic lines when inspection starts from the end of the log. This study evaluates deterministic log-cleaning, narrow-masking, and clean-reference filtering rules on all 66 public 2023 Spring Boot 2.6.12 terminal recordings released by Huang et al. (CSEE&T 2025; `arXiv:2502.15912`; [Zenodo `14885823`](https://zenodo.org/records/14885823)).

Across 88 scored default `./gradlew build` failures from 20 participants, last-candidate selection (`M0`) matched annotated failure evidence in 59 cases. Stripping lines shared with another participant's clean build on the same operating system (`M1`) raised evidence-line hits to 74 of 88 without dropping any captured evidence line. In a post-hoc comparison prompted by auditing the removed noise, selecting the last candidate preceding `BUILD FAILED` (`before_status`) reached 75 of 88, falling back to the final candidate when the status marker was absent.

A selected line counts as an evidence-line hit when it identifies either the failing task or a more specific diagnostic cause, such as a missing file or incompatible method signature. Candidate extraction and reference filtering are scored orthogonally so that upstream extraction misses remain distinct from filter losses. Results are stratified between Java wrapper startup failures and failures that entered the Gradle process.

## Core Results (`v1.2` Retrospective Full-Corpus Audit)

| Scored Subset | `N` | `M0` (Last Candidate) | `M1` (Ref Denoising) | `exact_ref` | `before_status` (Before `BUILD FAILED`) | Step 1 (`all / partial / none`) | Step 2 (Ref Dropped) |
|---|---:|---:|---:|---:|---:|---|---:|
| All failed invocations (`all_reviewed`) | 88 | 59/88 | 74/88 | 74/88 | **75/88** | `84 / 1 / 3` | `0/85` |
| Java wrapper startup failures (`wrapper_startup`) | 57 | 57/57 | 57/57 | 57/57 | 57/57 | `57 / 0 / 0` | `0/57` |
| **Entered Gradle process (`gradle_process`)** | **31** | **2/31** | **17/31** | **17/31** | **18/31** | **`27 / 1 / 3`** | **`0/28`** |
| Gradle process, excluding known cross-version `EVAL-30` | 30 | 2/30 | 17/30 | 17/30 | **18/30** | `27 / 1 / 2` | `0/28` |
| Gradle process, confirmed same Gradle `7.5.1` in slice | 14 | 2/14 | 12/14 | 12/14 | **13/14** | `14 / 0 / 0` | `0/14` |

### Error Decomposition and Upstream Bottlenecks

Auditing all 86 non-evidence lines removed by `M1` showed that every removed line occurred after `BUILD FAILED`. Verbatim reference matching (`exact_ref`) produced identical hit counts to normalized narrow-mask matching, achieving 74 of 88 overall and 17 of 31 inside Gradle.

A single cross-environment template mismatch explains the one-case gap between `M1` and `before_status`. In `EVAL-16`, the clean openSUSE reference recorded `git` failing to launch with `error=2`, whereas the failing invocation ended with `exit value 128`, preventing reference removal. Truncating before `BUILD FAILED` bypassed that trailing message and selected line 158, which reported the missing `tools.jar`.

Orthogonal two-step accounting isolated extraction misses from filtering behavior. Step 1 captured all annotated evidence lines in 84 of 88 invocations, partially captured `EVAL-26` by missing the TestKit exception class on line 4053, and missed all evidence in 3 builds: the missing `SingleFileReport.setDestination` signature on line 15168 of `EVAL-30` and two plugin configuration failures in `I12/opensuse`. Across all 85 invocations with at least one captured evidence line, Step 2 dropped zero annotated lines (`0/85`).

Among the 13 Gradle failures missed by `before_status`, 3 were those complete extraction misses and 10 selected generic test or compiler summary wrappers, namely 6 JUnit messages reading `There were failing tests.` and 4 Kotlin messages reading `Compilation error.` Isolating extraction from reference denoising therefore locates the main ceiling in generic summary wrappers and uncaptured error patterns rather than over-aggressive filtering.

---

## Repository Structure

```text
build-log-diagnosis-pilot/
├── src/
│   └── slice_and_diagnose.py           # Core 405-line pure-Python module (SHA-256 locked)
├── scripts/
│   ├── review_episode_inventory.py     # Raw terminal ANSI/cursor parser & outcome scanner
│   └── run_revision_eval.py            # Self-contained v1.2 replay & SHA-256 lock verifier
├── tests/
│   ├── test_slice_and_diagnose.py      # 9 core protocol & narrow-masking boundary tests
│   └── test_revision_inventory.py      # 4 inventory & freeze-lock tamper detection tests
├── data/
│   ├── raw/
│   │   └── raw_manifest.sha256         # SHA-256 fingerprint for Zenodo 14885823 Artifacts.7z
│   └── v1_2/
│       ├── freeze_receipt.json         # Self-contained 4-file SHA-256 freeze lock
│       ├── references.json             # 6 cross-participant same-OS clean references
│       └── curated_invocations.jsonl   # 3 dev_probe + 32 curated/reviewed eval slices
├── results/
│   ├── outcome_inventory.csv           # All 66 recordings inclusion/exclusion inventory
│   ├── per_invocation_ledger.csv       # 88 scored invocations with line-level evidence & hits
│   ├── summary_matrix.json             # Stratified hit rates & Step 1 / Step 2 breakdowns
│   ├── source_recordings.sha256        # SHA-256 fingerprints of all 66 raw recordings
│   └── reproduction_check.json         # Clean replay & integrity verification record
└── docs/
    ├── slicing_and_matching_protocol.md  # Frozen v1.1 cleaning/masking spec (SHA-256 locked, verbatim)
    ├── one_page_case_brief.md            # Concise experiment brief & 3 verifiable cases (ZH)
    └── audit_notes.md                    # Full boundary review & freeze verification notes (ZH)
```

> The verbatim `v1.1` protocol retains its original paths `../data/reference_manifest.csv` and `../data/invocation_manifest.csv`. Offline `v1.2` replay reads inputs from `data/v1_2/` and verifies the protocol file against its recorded SHA-256 digest in [freeze_receipt.json](data/v1_2/freeze_receipt.json).

---

## Quick Verification

The unit test suite runs offline without downloading raw recordings. It verifies that cleaning ANSI escape sequences, carriage returns, and backspaces preserves 1-based line indices, that narrow masking retains diagnostic tokens such as JDK versions and exit codes, and that candidate extraction, two-step scoring, and `v1.2` SHA-256 freeze-lock checks behave as specified.

```bash
python -m pytest -v
# or with uv:
uv run --with pytest python -m pytest -v
```

Expected outcome: `13 passed`.

---

## Full Offline Corpus Replay (`Artifacts.7z`)

Replaying the full 66-recording audit requires the 123.5 MB archive from Zenodo.

1. Download `Artifacts.7z` from [Zenodo record `14885823`](https://zenodo.org/records/14885823) and place it at `data/raw/Artifacts.7z`.
2. Verify checksums against [data/raw/raw_manifest.sha256](data/raw/raw_manifest.sha256) (MD5 `2e24d07ec6403c16154cff9a12cce2fa`; SHA-256 `5fd41eaa3c5ac897558f6007037d02c9bdab7eca136d7da29ca39053e7a0a809`).
3. Extract into `data/raw/extracted/` so that `data/raw/extracted/Artifacts/2023-Intervention/Log file and Recording-2023/` contains all 66 `*/java/*/script/pj2-*.out` recordings.
4. Execute the self-contained replay script, which validates [data/v1_2/freeze_receipt.json](data/v1_2/freeze_receipt.json) before scoring:

```bash
python scripts/run_revision_eval.py --out tmp/replay_check
```

All four output files (`outcome_inventory.csv`, `per_invocation_ledger.csv`, `source_recordings.sha256`, and `summary_matrix.json`) match [results/](results/summary_matrix.json) byte-for-byte.

---

## Scope and Data Attribution

This study covers static single-build diagnostic cue selection on default `./gradlew build` invocations of Spring Boot 2.6.12; it does not evaluate Maven, CMake, or Autotools builds, nor does it decompose the instructional intervention reported in the source paper. Clean-reference pairing matches operating system and project release across distinct participants, whereas JDK version is not controlled.

Raw terminal recordings originate from the public dataset accompanying Huang et al. (CSEE&T 2025; `arXiv:2502.15912`; [Zenodo `14885823`](https://zenodo.org/records/14885823)). This repository distributes only derived inventories, line-number indices, evaluation code, and aggregated results.
