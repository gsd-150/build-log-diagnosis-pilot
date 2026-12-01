# P1 `v1.2` 全语料复核、冻结锁与边界说明

更新日期：2026-12-02。本文档汇总 `build_log_diagnosis_pilot` 现行自包含 `v1.2` 版本的完整冻结校验、语料边界复查记录、分维结果表与引用口径。

---

## 1. 自包含冻结锁与复现校验

- **独立 `v1.2` SHA-256 冻结锁**（[data/v1_2/freeze_receipt.json](../data/v1_2/freeze_receipt.json)）：
  - [data/v1_2/references.json](../data/v1_2/references.json)（6 份跨参与者同 OS 干净参照）：`2dd9b39c12359c721f5942df29b0858bef6de971da38a138e3363b289ea72cf1`
  - [data/v1_2/curated_invocations.jsonl](../data/v1_2/curated_invocations.jsonl)（`3 dev_probe` + `32` 人工/复核 `eval` 调用）：`207282dfce0ad2abd900bee30f4670b59393f7b501c971e9d61122a9226e1772`
  - [docs/slicing_and_matching_protocol.md](slicing_and_matching_protocol.md)：`b7de6b89d72d8c1ac0a1d5fda4b92712afb7cac9676184105107e3d86251b86c`
  - [src/slice_and_diagnose.py](../src/slice_and_diagnose.py)（405 行纯 Python 核心模块）：`f99f4be0c82a3cc7215e3ffd11937d08c5f92719505d21a3664762ccecc31220`
- **主目录结果指纹**（[results/reproduction_check.json](../results/reproduction_check.json)）：
  - [results/outcome_inventory.csv](../results/outcome_inventory.csv)：`16add9988b0ec777dcb1850b51f218aba620698d6af324e6baa9a6689c9814ea`
  - [results/per_invocation_ledger.csv](../results/per_invocation_ledger.csv)：`3d8bcab0a3e3981ab0dec1cbbfeb1e93279d79b0b380c48949802c97955ab1ed`
  - [results/source_recordings.sha256](../results/source_recordings.sha256)：`8a7453ca34234386880fc933365c038ddbbe4130f46029fc0ef3ce8ae3318b81`
  - [results/summary_matrix.json](../results/summary_matrix.json)：`a017d9c64f710937f4eb13cd1ebfe3ca0e8fa646cf068095ba3f009eb88d930b`
- **离线验证结果**：
  - `uv run --with pytest python -m pytest -v`：**13/13 PASSED**（9 项核心协议边界单测 + 4 项 `v1.2` 终端盘点与冻结锁防篡改单测）。
  - 从上游公开包 [Zenodo `14885823`](https://zenodo.org/records/14885823)（`Artifacts.7z`，MD5 `2e24d07ec6403c16154cff9a12cce2fa`，SHA-256 见 [raw_manifest.sha256](../data/raw/raw_manifest.sha256)）重新解出 2023 年全部 66 份录制，**66/66 逐字节一致**。
  - 空目录独立复跑 [scripts/run_revision_eval.py](../scripts/run_revision_eval.py) 产出与 [results/](../results/summary_matrix.json) **4/4 文件逐字节一致**。
  - 初版 `v1.1` 的 4 份 `Gate G2` 冻结原件与 2 份初版结果表单独保存在本地历史归档中，SHA-256 保持原字节完好（本公开仓库仅发布自包含 `v1.2` 主线）。

---

## 2. 语料边界与复查备注

- **排除边界**：逐条核查 [results/outcome_inventory.csv](../results/outcome_inventory.csv) 全部 **59 条 `variant_or_unresolved_boundary`**，确为非默认参数/子任务命令或并发双终端交错输出（集中在 `I5`），**0 条干净单终端默认 `./gradlew build` 失败被误排**。2 名未计分参与者（`I7`、`I13`）确无失败构建。
- **粘连边缘重试**：全语料存在 1 处因进度条粘连（`...IDLEBUILD FAILED in 15s`）未被 `\bBUILD FAILED` 扫出的调用：`I4/opensuse` L548–624（L591），经核查属 `EVAL-02`（`:javadoc`）后的同签名重试，不影响 88 例计分集及任何命中指标（仅说明 `same_signature_retry` 实为 87 而非 86）。
- **关键修订与去重核实**：
  - `R12-I5-opensuse-tools-jar`（L38263–38317）为 `I5` 安装 `git`（L38318）之前的首次默认 `./gradlew build` `tools.jar` 失败，替换后置重试 `EVAL-07`（L38837）并恢复 `M1` 命中（L38273）。
  - `R12-I12-opensuse-java-platform`（L1601）与 `R12-I12-opensuse-plugin-classpath`（L1811）为 `I12` 编辑 `build.gradle` 触发的插件配置失败，被核心正则完全漏检（`Step 1 = none_captured`）。
  - `EVAL-26` 补入 L4053（`partial_captured`）、`EVAL-30` 改锁直接缺失方法签名 L15168（`none_captured`），解除证据标签对候选规则的耦合。
  - 核查 `I12/opensuse` 全部 4 份 `bash_history`（112 行）与录制正文，未发现 `zypper` 或 `git` 安装命令；`EVAL-16/17` 仅表述为 openSUSE 参照模板（`error=2`）与实际尾部（`exit 128`）失配。
  - 6 份参照录制开局均出现过 `JAVA_HOME` 包装器报错（因此“零失败”仅指无 `BUILD FAILED`）；`REF_OPENSUSE_I6`（`[481, 602]`）的 `Gradle 7.5.1` 核证行 `L461` 来自 20 行前被中断的首次 wrapper 解压（中间仅配置 `JAVA_HOME`）。

---

## 3. `v1.2` 分维汇总矩阵与口径边界

| 计分范围 | 样本数 `N` | 末条候选 `M0` | 参照消噪 `M1` | 原样文本参照 `exact_ref` | `BUILD FAILED` 前末条 `before_status` | Step 1（完整/部分/漏检） | Step 2 参照误删 |
|---|---:|---:|---:|---:|---:|---|---:|
| 全部失败调用（`all_reviewed`） | 88 | 59/88 | 74/88 | 74/88 | **75/88** | `84 / 1 / 3` | `0/85` |
| 仅 Java 包装器启动失败（`wrapper_startup`） | 57 | 57/57 | 57/57 | 57/57 | 57/57 | `57 / 0 / 0` | `0/57` |
| **已进入 Gradle 进程（`gradle_process`）** | **31** | **2/31** | **17/31** | **17/31** | **18/31** | **`27 / 1 / 3`** | **`0/28`** |
| 已进入 Gradle，排除已知跨版本 `EVAL-30` | 30 | 2/30 | 17/30 | 17/30 | **18/30** | `27 / 1 / 2` | `0/28` |
| 已进入 Gradle 且切片内确证同版 Gradle `7.5.1` | 14 | 2/14 | 12/14 | 12/14 | **13/14** | `14 / 0 / 0` | `0/14` |
| 初版 30 例谱系（`original_case_lineage`，含修订） | 30 | 3/30 | 18/30 | 18/30 | **19/30** | `28 / 1 / 1` | `0/29` |

### 报告口径约束

1. **事后全量复核定位**：`v1.2` 是在保持核心算法模块 `src/slice_and_diagnose.py` 原字节不变的前提下，对 2023 年全部 66 份录制开展的事后全量复核，不表述为“88 例事前盲标”。初版 30 例事前盲标底稿单独留存本地归档仅作历史追溯。
2. **指标与环境配对边界**：指标为“证据行命中”（而非全部底层根因定位）；参照配对控制同 OS、同 Spring Boot 2.6.12 发布源码、同默认命令、跨参与者与 `233/233 executed`，**未控制 JDK 版本**。
3. **不超口径表述**：不使用“零候选漏检”、“6 例具体根因”、“4 例 openSUSE 均手动安装 git”或“参照过滤优于 `BUILD FAILED` 前截尾”。
4. **封板原则**：现行自包含 `v1.2`（`data/v1_2/`、`results/`）与本地历史归档均已封板；后续新算法实验（结构化失败树穿透外壳、插件异常抽取补全、环境指纹动态参照）应另建独立分支，不改动现有冻结锁与结果。
