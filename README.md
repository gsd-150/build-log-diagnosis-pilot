# Build Log Diagnosis Pilot (`Spring Boot 2.6.12 / Gradle`)

Offline empirical evaluation of single-build failure cue selection, narrow log masking, cross-participant same-OS clean-reference denoising, and two-step evidence accounting on real terminal build recordings from Zenodo `14885823` (`arXiv:2502.15912`).

Given all **66** 2023 Spring Boot 2.6.12 default `./gradlew build` terminal recordings (**20** scored participants, **`N = 88`** scored failed invocations = **57** Java wrapper startup failures + **31** Gradle-process failures, with `3` `dev_probe` cases held out for rule design), this benchmark compares:

1. **`M0` (Unfiltered Last Candidate)**: selecting the last extracted error candidate in the build slice.
2. **`M1` (Narrow-Masked Reference Denoising)**: filtering candidates matching normalized templates from a cross-participant, same-OS clean full-build reference (`233/233 executed`, zero `BUILD FAILED`, Gradle `7.5.1`) while preserving diagnostic tokens (JDK versions, command names, task names, exit codes).
3. **`exact_ref` (Exact-Text Reference Filter)**: post-hoc ablation matching unmasked candidate lines against the same reference.
4. **`before_status` (Pre-`BUILD FAILED` Truncation)**: post-hoc structural baseline selecting the last candidate strictly before `BUILD FAILED` (or the last candidate when no `BUILD FAILED` marker exists).

Every invocation is audited under an orthogonal two-step framework separating **Step 1 (candidate extraction coverage)** from **Step 2 (reference false-drop rate among captured evidence)**.

> **Scope & methodology note**: This repository contains the self-contained **`v1.2` retrospective full-corpus audit** over all 66 recordings while holding the 405-line core module (`src/slice_and_diagnose.py`) and cleaning/masking protocol (`docs/slicing_and_matching_protocol.md`) byte-for-byte frozen under SHA-256. Metrics measure **evidence-line hit** (including verified task-level failure shells when `--info` is absent), not universal deep root-cause localization; reference pairing controls OS, release source, command, and cross-participant execution (`233/233 executed`), and does **not** control JDK version.

---

## Core Results (`v1.2` Retrospective Full-Corpus Audit)

| Scored Subset | `N` | `M0` (Last Candidate) | `M1` (Ref Denoising) | `exact_ref` | `before_status` (Before `BUILD FAILED`) | Step 1 (`all / partial / none`) | Step 2 (Ref Dropped) |
|---|---:|---:|---:|---:|---:|---|---:|
| All failed invocations (`all_reviewed`) | 88 | 59/88 | 74/88 | 74/88 | **75/88** | `84 / 1 / 3` | `0/85` |
| Java wrapper startup failures (`wrapper_startup`) | 57 | 57/57 | 57/57 | 57/57 | 57/57 | `57 / 0 / 0` | `0/57` |
| **Entered Gradle process (`gradle_process`)** | **31** | **2/31** | **17/31** | **17/31** | **18/31** | **`27 / 1 / 3`** | **`0/28`** |
| Gradle process, excluding known cross-version `EVAL-30` | 30 | 2/30 | 17/30 | 17/30 | **18/30** | `27 / 1 / 2` | `0/28` |
| Gradle process, confirmed same Gradle `7.5.1` in slice | 14 | 2/14 | 12/14 | 12/14 | **13/14** | `14 / 0 / 0` | `0/14` |

### Key Empirical Findings

- **Post-`BUILD FAILED` noise dominance**: All **86** non-evidence lines filtered by `M1` occur **after `BUILD FAILED`** (`86/86`), and exact-text reference matching (`exact_ref`) yields identical `74/88` (`17/31`) hits.
- **Simple structural truncation beats static reference templates on this corpus**: `before_status` reaches **`75/88` (`18/31` on Gradle)**—outperforming `M1` by `+1` on `EVAL-16`, where the openSUSE clean reference logs a `git` startup failure (`error=2`) while `EVAL-16` logs `git` `exit value 128`, causing template mismatch; truncating before `BUILD FAILED` cleanly recovers `L158` (`tools.jar` missing).
- **Decoupled extractor misses vs. zero reference false drops**: Under independent evidence review, Step 1 exposes **`1` partial capture** (`EVAL-26`, missing `L4053` TestKit exception class) and **`3` complete misses** (`EVAL-30`, missing `L15168` `SingleFileReport.setDestination` method signature; plus two `I12/opensuse` Gradle plugin configuration errors). Among the 85 invocations with at least one captured evidence line, Step 2 reference false drops are **`0/85`**.
- **Remaining ceiling (`13/31` misses under `before_status`)**: **10** generic trailing summary shells (`6` JUnit `> There were failing tests.` + `4` Kotlin `> Compilation error.`) plus the **3** extractor misses above (`M1` adds `EVAL-16`'s openSUSE `git` template mismatch).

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

> **Note on frozen protocol**: `docs/slicing_and_matching_protocol.md` is kept byte-for-byte intact to satisfy the SHA-256 lock in [data/v1_2/freeze_receipt.json](data/v1_2/freeze_receipt.json); its original references to `../data/reference_manifest.csv` and `../data/invocation_manifest.csv` reflect the initial v1.1 layout, whereas this self-contained v1.2 release reads exclusively from `data/v1_2/`.

---

## Quick Verification (No Raw Dataset Download Required)

The unit test suite verifies all protocol boundaries (ANSI/`\r`/`\b` cleaning preserving exact 1-based `bytes.splitlines()` line numbers, narrow masking vs. Drain-style numeric wildcards, `no_candidates_in_fail` vs. `empty_after_filter`, decoupled Step 1/Step 2 scoring, terminal shell-edit parsing, and `v1.2` SHA-256 lock tamper detection) completely offline:

```bash
python -m pytest -v
# or with uv:
uv run --with pytest python -m pytest -v
```

Expected result: **`13 passed`**.

---

## Full Offline Corpus Replay (`Artifacts.7z`)

Because the upstream third-party dataset (`Artifacts.7z`, 123.5 MB) exceeds GitHub's 100 MB file limit, raw recordings are excluded from this repository and fetched directly from Zenodo:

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
