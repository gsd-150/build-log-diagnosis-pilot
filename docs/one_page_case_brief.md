# P1 一页实验简报

## 实验范围

复核 Zenodo 14885823 中 2023 年的 66 份 Spring Boot 2.6.12 终端录制，审查默认 `./gradlew build` 的失败调用。证据使用原始录制的 1-based 行号。按同录制、同故障签名保留首个边界可核实的调用。v1.2 是事后复核，共 20 名参与者、88 次计分调用，3 个开发样本留作规则探索。 [公开数据](https://zenodo.org/records/14885823) · [纳入与排除明细](../results/outcome_inventory.csv)

成功参照来自同 OS、同一 Spring Boot 发布源码和同命令的另一名参与者，单次实际执行 233/233 项任务。Gradle 版本确证为同版 14 例、已知跨版本 1 例、未确认 16 例。Java 启动失败的 57 例未进入 Gradle。配对口径未控制 JDK。 [逐例账本](../results/per_invocation_ledger.csv)

## 证据行命中

| 计分范围 | 末条候选 M0 | 参照消噪 M1 | `BUILD FAILED` 前末条 |
|---|---:|---:|---:|
| 全部失败调用 | 59/88 | 74/88 | **75/88** |
| Java 启动失败 | 57/57 | 57/57 | 57/57 |
| 已进入 Gradle | 2/31 | 17/31 | **18/31** |
| 已进入 Gradle，排除已知跨版本个案 | 2/30 | 17/30 | **18/30** |

各方法共享候选提取。按状态行截尾的对照在无 `BUILD FAILED` 时取最后候选。M1 滤除的 86 行均在 `BUILD FAILED` 之后。原样文本匹配参照也命中 74/88。两项补充对照均在事后加入。 [汇总矩阵](../results/summary_matrix.json)

按复核后的证据标签计，候选抽取完整捕获 **84/88**，部分捕获 1 例，全部漏检 3 例。已抽到至少一条证据的 85 例中，参照过滤未删除标注证据。证据行包括可验证的任务或失败症状。 [自包含冻结清单](../data/v1_2/curated_invocations.jsonl) · [逐例账本](../results/per_invocation_ledger.csv)

## 三个可复查案例

- **EVAL-05** · M1 从尾部 `git` 噪声回到 L1073，指出 `:checkstyleNohttp` 处理项目根目录的残留 RPM 安装包时抛错。
- **EVAL-16** · openSUSE 参照里的 `git` 启动报错与失败调用的 `exit 128` 文本不同。M1 仍选尾部噪声，状态行截尾选中 L158 的 `tools.jar` 缺失提示。
- **EVAL-30** · L15168 记录缺失方法签名，候选规则没有提取它。L15167 是任务创建失败的上层提示。该调用的 Gradle 8.4 与成功参照 7.5.1 为已知跨版本配对。 [逐例账本](../results/per_invocation_ledger.csv)

这次复核说明了样本漏收、候选漏检与后置噪声怎样影响结果。初版 30 例历史底稿单独保存在本地归档中仅作追溯。 [复核与边界说明](audit_notes.md) · [复跑凭证](../results/reproduction_check.json)
