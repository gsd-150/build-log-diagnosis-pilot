# Gradle 构建日志复核记录（v1.2）

2026 年 12 月 2 日更新。本次复核检查了 66 份终端录制：哪些构建失败应当计入，选中的日志行能说明什么，以及从原始录制重跑能否得到相同结果。

v1.1 计划评估 30 例，当时定下的提取规则一直沿用到 v1.2。后来按同一套规则重新检查全部录制，最终计入 88 次失败构建。原协议保留了初版的文件路径。复现本次结果时，请使用 v1.2 的参照记录和样本清单。[原始协议](slicing_and_matching_protocol.md) · [参照记录](../data/v1_2/references.json) · [样本清单](../data/v1_2/curated_invocations.jsonl)

## 1. 怎样核对复跑结果

复跑脚本先核对四份输入文件的 SHA-256。下面列出本次复核使用的版本。[校验清单](../data/v1_2/freeze_receipt.json)

- [data/v1_2/references.json](../data/v1_2/references.json)（6 份跨参与者同 OS 干净参照）：`2dd9b39c12359c721f5942df29b0858bef6de971da38a138e3363b289ea72cf1`
- [data/v1_2/curated_invocations.jsonl](../data/v1_2/curated_invocations.jsonl)（`3 dev_probe` + `32` 人工/复核 `eval` 调用）：`207282dfce0ad2abd900bee30f4670b59393f7b501c971e9d61122a9226e1772`
- [docs/slicing_and_matching_protocol.md](slicing_and_matching_protocol.md)：`b7de6b89d72d8c1ac0a1d5fda4b92712afb7cac9676184105107e3d86251b86c`
- [src/slice_and_diagnose.py](../src/slice_and_diagnose.py)（405 行纯 Python 核心模块）：`f99f4be0c82a3cc7215e3ffd11937d08c5f92719505d21a3664762ccecc31220`

四份输出也有各自的 SHA-256，可用于核对重跑得到的文件。[结果校验记录](../results/reproduction_check.json)

- [results/outcome_inventory.csv](../results/outcome_inventory.csv)：`16add9988b0ec777dcb1850b51f218aba620698d6af324e6baa9a6689c9814ea`
- [results/per_invocation_ledger.csv](../results/per_invocation_ledger.csv)：`3d8bcab0a3e3981ab0dec1cbbfeb1e93279d79b0b380c48949802c97955ab1ed`
- [results/source_recordings.sha256](../results/source_recordings.sha256)：`8a7453ca34234386880fc933365c038ddbbe4130f46029fc0ef3ce8ae3318b81`
- [results/summary_matrix.json](../results/summary_matrix.json)：`a017d9c64f710937f4eb13cd1ebfe3ca0e8fa646cf068095ba3f009eb88d930b`

运行 `uv run --with pytest python -m pytest -v` 时，13 项测试全部通过。其中 9 项检查日志提取规则的边界，另外 4 项检查终端记录的统计和 v1.2 的文件校验。

从 `Artifacts.7z` 重新解出的 66 份 2023 年录制，与原始记录逐字节一致。压缩包的 MD5 为 `2e24d07ec6403c16154cff9a12cce2fa`。在空目录中运行复核脚本，得到的四份输出也与仓库里的结果逐字节一致。[原始录制](https://zenodo.org/records/14885823) · [压缩包 SHA-256](../data/raw/raw_manifest.sha256) · [复跑脚本](../scripts/run_revision_eval.py) · [汇总结果](../results/summary_matrix.json)

v1.1 在 `Gate G2` 阶段保存的 4 份原件和 2 份初版结果表另存于本地历史归档，保留了当时的 SHA-256。

---

## 2. 哪些构建计入了这次复核

逐条复查 59 条标为 `variant_or_unresolved_boundary` 的记录后，排除原因有两类：命令用了非默认参数或指定了子任务，或者两个终端的输出交错，无法可靠区分。后一种情况主要出现在 `I5`。这 59 条中没有误排可单独辨认的默认 `./gradlew build` 失败。`I7` 和 `I13` 的录制里也没有失败构建。[纳入与排除记录](../results/outcome_inventory.csv)

有一次重试容易漏数。`I4/opensuse` 的第 591 行把进度条和状态连写成 `...IDLEBUILD FAILED in 15s`，正则 `\bBUILD FAILED` 没有匹配到。读回第 548–624 行可以看到，这是 `EVAL-02` 的 `:javadoc` 故障再次出现。同类重试应计 87 次，原记录为 86 次。此次重试不改变 88 个计分样本或各方法的命中数。

以下几处判断可以对着原始行号复查。

- `I5` 首次运行默认命令并遇到 `tools.jar` 缺失，是在安装 `git`（L38318）之前。这次复核取 L38263–38317 的 `R12-I5-opensuse-tools-jar`，替换了后来重试的 `EVAL-07`（L38837）。参照过滤选中了 L38273。
- `I12` 改过 `build.gradle` 后出现了两次插件配置失败，分别在 L1601（`R12-I12-opensuse-java-platform`）和 L1811（`R12-I12-opensuse-plugin-classpath`）。提取规则两次都漏掉了证据行。
- 对照原始录制重新标注后，`EVAL-26` 补入 L4053，属于部分漏检。`EVAL-30` 的 L15168 直接给出了缺失的方法签名，提取规则漏掉了这一行。
- `I12/opensuse` 的四份 `bash_history` 共 112 行。命令历史和录制正文里都没找到用 `zypper` 或其他命令安装 `git` 的记录。对 `EVAL-16/17`，能从日志确认的是两条消息不同：参照里是 `error=2`，失败构建末尾是 `exit 128`。
- 六份参照录制开头都出现过 `JAVA_HOME` 启动错误。判定参照构建成功，看的是该段日志中没有 `BUILD FAILED`。`REF_OPENSUSE_I6` 的参照片段为 L481–602，版本号 `Gradle 7.5.1` 出现在 L461，属于早先中断的首次 wrapper 解压。两段之间只配置了 `JAVA_HOME`。

---

## 3. 各类失败构建的命中次数

| 计分范围 | 样本数 `N` | 末条候选 `M0` | 参照消噪 `M1` | 原样文本参照 `exact_ref` | `BUILD FAILED` 前末条 `before_status` | Step 1（完整/部分/漏检） | Step 2 参照误删 |
|---|---:|---:|---:|---:|---:|---|---:|
| 全部失败调用（`all_reviewed`） | 88 | 59/88 | 74/88 | 74/88 | **75/88** | `84 / 1 / 3` | `0/85` |
| 仅 Java 包装器启动失败（`wrapper_startup`） | 57 | 57/57 | 57/57 | 57/57 | 57/57 | `57 / 0 / 0` | `0/57` |
| **已进入 Gradle 进程（`gradle_process`）** | **31** | **2/31** | **17/31** | **17/31** | **18/31** | **`27 / 1 / 3`** | **`0/28`** |
| 已进入 Gradle，排除已知跨版本 `EVAL-30` | 30 | 2/30 | 17/30 | 17/30 | **18/30** | `27 / 1 / 2` | `0/28` |
| 已进入 Gradle 且切片内确证同版 Gradle `7.5.1` | 14 | 2/14 | 12/14 | 12/14 | **13/14** | `14 / 0 / 0` | `0/14` |
| 初版 30 例谱系（`original_case_lineage`，含修订） | 30 | 3/30 | 18/30 | 18/30 | **19/30** | `28 / 1 / 1` | `0/29` |

### 如何解读结果

1. v1.2 是事后复核。最初 30 例的事前盲标底稿保存在本地归档，88 次构建的结果来自对全部录制的重新检查。
2. 命中表示选中的行提供了失败证据。有的行能指出缺失的方法，有的只能指出哪个任务失败。参照来自另一名参与者，操作系统、Spring Boot 2.6.12 发布源码及默认命令相同，参照构建执行了全部 233 项任务。配对时没有控制 JDK 版本。
3. 在 88 次失败构建中，候选提取漏掉了 3 次的全部标注证据。参照过滤命中 74 次，取 `BUILD FAILED` 前的末条候选命中 75 次。

4. `data/v1_2/` 和 `results/` 保存的是这次复核的数据与结果。后续若要试验新的提取或过滤规则，应使用独立分支，以便复现这里的数字。
