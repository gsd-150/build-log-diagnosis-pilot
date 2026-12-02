# Finding the Failure in a Gradle Build Log

When a Gradle build fails, the terminal can keep printing errors after `BUILD FAILED`. If you start with the last error in the log, how often does it point you to the failure? This project uses 66 terminal recordings of people building Spring Boot 2.6.12 to test a few ways of choosing which line to read first.

Across 88 failed build attempts, taking the last candidate line picked up evidence of the failure 59 times. Filtering out lines that also appeared in another participant’s successful build on the same operating system raised that to 74. Looking for the last candidate before `BUILD FAILED` found evidence in 75 cases. When the marker was absent, that rule used the last candidate in the log.

A line counts as a hit if it identifies the failing task or gives more specific evidence, such as a missing file. The audit records where the extractor missed relevant lines and where a filter discarded one. The results below also separate Java wrapper startup failures from failures inside Gradle.

## Core Results (`v1.2` Retrospective Full-Corpus Audit)

| Scored Subset | `N` | `M0` (Last Candidate) | `M1` (Ref Denoising) | `exact_ref` | `before_status` (Before `BUILD FAILED`) | Step 1 (`all / partial / none`) | Step 2 (Ref Dropped) |
|---|---:|---:|---:|---:|---:|---|---:|
| All failed invocations (`all_reviewed`) | 88 | 59/88 | 74/88 | 74/88 | **75/88** | `84 / 1 / 3` | `0/85` |
| Java wrapper startup failures (`wrapper_startup`) | 57 | 57/57 | 57/57 | 57/57 | 57/57 | `57 / 0 / 0` | `0/57` |
| **Entered Gradle process (`gradle_process`)** | **31** | **2/31** | **17/31** | **17/31** | **18/31** | **`27 / 1 / 3`** | **`0/28`** |
| Gradle process, excluding known cross-version `EVAL-30` | 30 | 2/30 | 17/30 | 17/30 | **18/30** | `27 / 1 / 2` | `0/28` |
| Gradle process, confirmed same Gradle `7.5.1` in slice | 14 | 2/14 | 12/14 | 12/14 | **13/14** | `14 / 0 / 0` | `0/14` |

### Where the choice of line mattered

All 86 lines removed as noise by the reference filter came after `BUILD FAILED`. Matching the successful log word for word gave the same hit counts as matching normalized templates: 74 of 88 overall and 17 of 31 inside Gradle.

One build accounts for the extra hit in `before_status`. In `EVAL-16`, the successful openSUSE log said `git` could not start (`error=2`). The failing build ended with a different message (`exit value 128`), so the reference filter kept it. Reading back from `BUILD FAILED` led to line 158, where the log reported a missing `tools.jar`.

Sometimes the decisive line never reached the filter. The extractor missed the TestKit exception class on line 4053 of `EVAL-26`, although it did find other evidence there. It missed all the evidence in three builds: the missing `SingleFileReport.setDestination` method on line 15168 of `EVAL-30`, and two plugin configuration failures in `I12/opensuse`. In the 85 builds where the extractor found evidence, the reference filter kept every annotated evidence line it received.

Of the 13 Gradle failures missed by `before_status`, three were those extraction misses. In the other ten, the selected line was a generic summary: six JUnit messages saying `There were failing tests.` and four Kotlin messages saying `Compilation error.`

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

> The original protocol still names `../data/reference_manifest.csv` and `../data/invocation_manifest.csv`, the paths used in v1.1. To replay v1.2, use the inputs in `data/v1_2/`. The replay script checks the original protocol against its recorded SHA-256 hash. [Freeze receipt](data/v1_2/freeze_receipt.json)

---

## Quick Verification (No Raw Dataset Download Required)

The tests run offline. They check that cleaning ANSI codes, carriage returns and backspaces preserves original line numbers, and that masking keeps diagnostic numbers such as JDK versions. They also cover shell edits, the difference between missing candidates and filtered candidates, the two scoring steps, and changes to files covered by the v1.2 checksums.

```bash
python -m pytest -v
# or with uv:
uv run --with pytest python -m pytest -v
```

Expected result: **`13 passed`**.

---

## Full Offline Corpus Replay (`Artifacts.7z`)

To replay the study on the original terminal recordings, download the 123.5 MB archive from Zenodo.

1. Download `Artifacts.7z` from [Zenodo record `14885823`](https://zenodo.org/records/14885823) and place it at `data/raw/Artifacts.7z`.
2. Verify integrity against [data/raw/raw_manifest.sha256](data/raw/raw_manifest.sha256) (MD5 `2e24d07ec6403c16154cff9a12cce2fa`, SHA-256 `5fd41eaa3c5ac897558f6007037d02c9bdab7eca136d7da29ca39053e7a0a809`).
3. Extract into `data/raw/extracted/` so that `data/raw/extracted/Artifacts/2023-Intervention/Log file and Recording-2023/` contains the 66 `*/java/*/script/pj2-*.out` recordings.
4. Run the self-contained replay script (which enforces [data/v1_2/freeze_receipt.json](data/v1_2/freeze_receipt.json) before scoring):

```bash
python scripts/run_revision_eval.py --out tmp/replay_check
```

All four output files (`outcome_inventory.csv`, `per_invocation_ledger.csv`, `source_recordings.sha256`, `summary_matrix.json`) reproduce [results/](results/summary_matrix.json) byte-for-byte.

---

## Data Attribution

Raw terminal recordings originate from the publicly released dataset accompanying `arXiv:2502.15912` ([Zenodo `14885823`](https://zenodo.org/records/14885823)). This repository distributes only derived inventories, line-number indices, evaluation code, and aggregated results.
