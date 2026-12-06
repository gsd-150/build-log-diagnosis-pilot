# Gradle 构建日志全语料复核记录（v1.2）

**研究周期**：2026年11月 – 2026年12月（本复核文档定稿于 2026 年 12 月 2 日）。本次审计核查了 Huang 等人（CSEE&T 2025，Zenodo `14885823`）公开的全部 66 份终端录制，逐一确认失败调用的纳入边界、选中日志行的诊断效力以及离线重跑的逐字节一致性。

初版 `v1.1` 仅面向 30 个评测样本冻结了清洗与抽取规则，现行 `v1.2` 在保持核心规则代码不变的前提下扩展至全语料 88 次失败调用。[原始协议](slicing_and_matching_protocol.md)受 SHA-256 锁定且保留了初版清单路径。

复现 `v1.2` 结果时，应改用自包含输入 [参照记录](../data/v1_2/references.json) 与 [调用清单](../data/v1_2/curated_invocations.jsonl)。

## 1. 自包含冻结锁与复跑校验

离线复跑脚本在计分前首先校验四份锁定输入文件的 SHA-256，校验清单见 [freeze_receipt.json](../data/v1_2/freeze_receipt.json)：

- [data/v1_2/references.json](../data/v1_2/references.json)（6 份跨参与者同操作系统干净参照）：`2dd9b39c12359c721f5942df29b0858bef6de971da38a138e3363b289ea72cf1`
- [data/v1_2/curated_invocations.jsonl](../data/v1_2/curated_invocations.jsonl)（3 条开发探测与 32 条人工或复核调用）：`207282dfce0ad2abd900bee30f4670b59393f7b501c971e9d61122a9226e1772`
- [docs/slicing_and_matching_protocol.md](slicing_and_matching_protocol.md)：`b7de6b89d72d8c1ac0a1d5fda4b92712afb7cac9676184105107e3d86251b86c`
- [src/slice_and_diagnose.py](../src/slice_and_diagnose.py)（405 行纯 Python 核心模块）：`f99f4be0c82a3cc7215e3ffd11937d08c5f92719505d21a3664762ccecc31220`

四份归档输出的 SHA-256 校验值记录于 [reproduction_check.json](../results/reproduction_check.json)：

- [results/outcome_inventory.csv](../results/outcome_inventory.csv)：`16add9988b0ec777dcb1850b51f218aba620698d6af324e6baa9a6689c9814ea`
- [results/per_invocation_ledger.csv](../results/per_invocation_ledger.csv)：`3d8bcab0a3e3981ab0dec1cbbfeb1e93279d79b0b380c48949802c97955ab1ed`
- [results/source_recordings.sha256](../results/source_recordings.sha256)：`8a7453ca34234386880fc933365c038ddbbe4130f46029fc0ef3ce8ae3318b81`
- [results/summary_matrix.json](../results/summary_matrix.json)：`a017d9c64f710937f4eb13cd1ebfe3ca0e8fa646cf068095ba3f009eb88d930b`

执行 `uv run --with pytest python -m pytest -v` 时，13 项测试全部通过，覆盖 9 项核心抽取边界测试及 4 项盘点与防篡改测试。从 [Zenodo 原始压缩包](https://zenodo.org/records/14885823)（MD5 `2e24d07ec6403c16154cff9a12cce2fa`，SHA-256 见 [raw_manifest.sha256](../data/raw/raw_manifest.sha256)）重新解压出的全部 66 份 2023 年录制与归档指纹逐字节一致。

在空输出目录运行 [run_revision_eval.py](../scripts/run_revision_eval.py) 所得四份产物与 [summary_matrix.json](../results/summary_matrix.json) 等归档结果逐字节一致。初版 `v1.1` 在 `Gate G2` 阶段冻结的四份原件与两份初版结果表保留于本地历史归档。

---

## 2. 样本纳入边界与关键修订核查

逐条复查 59 条标为 `variant_or_unresolved_boundary` 的排除记录可知，排除原因分为两类：使用了非默认命令参数或指定子任务，或者双终端并发交错输出导致无法切分单次调用，后者集中在 `I5`。全部 59 条排除记录中不存在被误排的干净默认 `./gradlew build` 失败；`I7` 与 `I13` 的录制中无失败构建，明细见 [outcome_inventory.csv](../results/outcome_inventory.csv)。

全语料仅发现 1 处因进度条字符粘连导致 `\bBUILD FAILED` 漏扫的边缘重试：`I4/opensuse` 第 591 行的 `...IDLEBUILD FAILED in 15s`。回查第 548 至 624 行可知，该调用为 `EVAL-02`（`:javadoc` 失败）之后的同签名重试，因此同类重试实为 87 次而非 86 次；该项不改变 88 个计分样本及任何方法的命中统计。

以下五项关键修订均可依据原始录制行号逐一复查：

- `I5` 首次运行默认命令并触发 `tools.jar` 缺失发生在安装 `git`（L38318）之前；本次复核纳入 L38263–38317 的 `R12-I5-opensuse-tools-jar` 替代后置重试 `EVAL-07`（L38837），`M1` 正确命中 L38273。
- `I12` 修改 `build.gradle` 后连续触发两次插件配置失败，分别位于 L1601（`R12-I12-opensuse-java-platform`）与 L1811（`R12-I12-opensuse-plugin-classpath`），核心抽取正则均未捕获。
- 解除标注对候选规则的耦合后，`EVAL-26` 补入 L4053 记作部分漏检，`EVAL-30` 改锁直接给出缺失方法签名的 L15168 并记作完全漏检。
- 核查 `I12/opensuse` 全部 4 份 `bash_history`（共 112 行）与录制正文，未发现 `zypper` 或其他安装 `git` 的命令；因此对 `EVAL-16/17` 仅如实记录参照模板（`error=2`）与失败末尾（`exit 128`）文本失配。
- 六份参照录制开头均出现过 `JAVA_HOME` 包装器报错，判定参照成功依据该构建切片内不含 `BUILD FAILED`；其中 `REF_OPENSUSE_I6`（L481–602）的 `Gradle 7.5.1` 版本行出现在 L461，来自稍早中断的首次 wrapper 解压，两段之间仅配置了 `JAVA_HOME`。

---

## 3. 分层命中率汇总

| 计分范围 | 样本数 `N` | 末条候选 `M0` | 参照消噪 `M1` | 原样文本参照 `exact_ref` | `BUILD FAILED` 前末条 `before_status` | Step 1（完整/部分/漏检） | Step 2 参照误删 |
|---|---:|---:|---:|---:|---:|---|---:|
| 全部失败调用（`all_reviewed`） | 88 | 59/88 | 74/88 | 74/88 | **75/88** | `84 / 1 / 3` | `0/85` |
| 仅 Java 包装器启动失败（`wrapper_startup`） | 57 | 57/57 | 57/57 | 57/57 | 57/57 | `57 / 0 / 0` | `0/57` |
| **已进入 Gradle 进程（`gradle_process`）** | **31** | **2/31** | **17/31** | **17/31** | **18/31** | **`27 / 1 / 3`** | **`0/28`** |
| 已进入 Gradle，排除已知跨版本 `EVAL-30` | 30 | 2/30 | 17/30 | 17/30 | **18/30** | `27 / 1 / 2` | `0/28` |
| 已进入 Gradle 且切片内确证同版 Gradle `7.5.1` | 14 | 2/14 | 12/14 | 12/14 | **13/14** | `14 / 0 / 0` | `0/14` |
| 初版 30 例谱系（`original_case_lineage`，含修订） | 30 | 3/30 | 18/30 | 18/30 | **19/30** | `28 / 1 / 1` | `0/29` |

### 口径与适用范围说明

1. `v1.2` 属于全语料事后复核而非 88 例事前盲标；最初 30 例的事前独立盲标底稿保存在本地归档，88 例结果来自对全部 66 份录制的统一复查。
2. 指标衡量的是证据行命中率而非具体根因修复率：命中行既包含缺失方法签名等直接故障线索，也包含指出失败任务的诊断行。干净参照来自另一名参与者的同操作系统、同 Spring Boot 2.6.12 源码及默认命令成功构建（执行全部 233 项任务），配对过程未控制 JDK 版本。
3. 在 88 次失败调用中，候选提取完全漏检 3 例；参照过滤 `M1` 命中 74 例，事后基线 `before_status` 命中 75 例。
4. `data/v1_2/` 与 `results/` 保持封板状态；后续尝试新的候选提取或失败层级回溯方法应另建独立分支，以确保本报告数字可随时复现。
