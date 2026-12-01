# P1 切取、候选提取、窄范围掩码与两步拆账冻结协议（v1.1 草案）

- **状态**：基于 3 例 `dev_probe`（`DEV-01..03`）与 3 份干净 OS 基线参照起草，**尚未在 30 例 `eval` 上运行 `M0/M1`**。v1.1 修正 §2 候选正则的漏检缺陷，并补齐 §1 行号口径与 §5 判定量定义（口径不变，G1 数值不受影响）。经春雪确认后，本协议与 `data/locked_evidence_chunxue.jsonl`、`data/invocation_manifest.csv`、`data/reference_manifest.csv` 一并计算 SHA-256 冻结（`Gate G2`）。
- **适用范围**：Zenodo `14885823`（`arXiv:2502.15912`）中 2023 年 **Spring Boot 2.6.12 / Gradle `./gradlew build`** 单次构建调用（清单见 [reference_manifest.csv](../data/reference_manifest.csv) 与 [invocation_manifest.csv](../data/invocation_manifest.csv)）。

---

## 1. 人工核定区间切取与终端控制符清洗

1. **原始行号口径**：每条调用严格读取 manifest 中人工核定的闭区间 `[start_raw_line, end_raw_line]`。`raw_line_no` 定义为 `Path.read_bytes().splitlines()` 的 1-based 序号：`\n`、`\r`、`\r\n` 均计一次行分隔。本语料含大量裸 `\r` 进度条刷新（如 `REF_CENTOS` 所在文件按 LF 仅 915 行、按 `splitlines()` 为 6799 行），**不得按 LF 物理行计数**。`start_preview` 与 `after_preview` 均按此口径核定；`after_preview` 是 `end_raw_line + 1` 的哨兵行，不属于切片内容。
2. **分段清洗顺序**（严格按此顺序逐行处理）：
   - 先用正则剥离 ANSI CSI/OSC 转义码；
   - 若行内出现内嵌的 `Build scan background action failed.`（前面紧粘 Gradle 实时进度条 `<===> ... > IDLE`），从该标记**第一次出现处**截断，只保留标记及其后半段；
   - `splitlines()` 已把裸 `\r` 拆成独立行；`clean_raw_line_segments` 内的 `\r` 拆分仅作防御性处理，不改变行号。若实现按 `\n` 读取原始字节，必须改用 `splitlines()` 以匹配 manifest；
   - 逐段处理 `\b` 退格（从当前片段已输出字符中弹出，空缓冲时忽略；仅作用于截断后保留的片段），剔除纯空白片段；
   - 每条输出的逻辑文本行携带其 `splitlines` 序号 `raw_line_no`，用于与预锁的 `E_gold` 精确比对。

---

## 2. 共用候选报错提取规则 `is_error_line(text)`

`M0`、`M1` 与成功参照模板提取 `S_succ` **严格共用同一条候选提取规则**：

1. **显式排除的纯汇总/引导尾部行**（不进入 `C_fail` 或 `C_succ`）：
   - `BUILD FAILED in ...` / `BUILD SUCCESSFUL in ...`
   - `* Try:` / `> Run with --...`（含 Gradle 7.5 合并输出的 `> Run with --info or --debug option to get more log output.`）
   - `* Get more help at https://help.gradle.org`
   - `FAILURE: Build failed with an exception.` / `FAILURE: Build completed with N failures.`
   - `A build scan was not published as you have not authenticated with server 'ge.spring.io'.`
   - `For more information, please see https://gradle.com/help/gradle-authenticating-with-gradle-enterprise.`
2. **纳入候选报错序列的确定性匹配模式**（按 `dev_probe` 及 Gradle 标准错误格式冻结，覆盖包装脚本、编译、测试失败行、Gradle 任务错误与后置异常）：
   - Wrapper / 顶层错误：`^ERROR:\s`
   - Gradle 任务失败摘要与原因行：`^Execution failed for task\b`、`^A problem occurred evaluating\b`、`^> (?:Could not|Javadoc generation failed|A failure occurred|Compilation error|There were failing tests|Process '|java\.lang\.|A build operation failed)`
   - 编译器与测试级具体错误行：`^e:\s`（Kotlin 编译器）、`^\S+ > .+ FAILED$`（JUnit 单测失败行）、`^(?:java|org|javax|net)\.[A-Za-z0-9_.$]+(?:Exception|Error)(?::|\s+at\s)`
   - 构建扫描与异常链：`^Build scan background action failed\.`、`^Caused by:\s`
   - Gradle Daemon 异常：`^Gradle build daemon disappeared`
   - （注：`> Task :... FAILED` 不进入候选——任务失败的真实原因由 `Execution failed for task`、`Caused by:` 链与 `> ` 原因行承载，`^\S+ > .+ FAILED$` 只覆盖测试类/用例失败行。v1.1 起本规则与 `scripts/build_b01_manifest.py` 的 `ERROR_LINE_RE` 一致。）
3. **顺序约定**：`C_fail` 按 `raw_line_no` 升序排列，同一行内多个片段按出现顺序排列；`M0/M1` 取 `[-1]` 依赖该顺序。

*(注：在 `B02` 冻结前可由春雪再复核上述规则是否覆盖标准 Gradle 输出结构；一经 `Gate G2` 冻结，跑完 `eval` 后绝不回头修改规则。)*

---

## 3. 冻结的窄范围掩码规则 `normalize_error_line(text)`

吸收 `Drain` 通用数值通配把 `JDK 8` 与 `JDK 17` 掩成同一模板的教训，本协议**严禁通用数字掩码**，仅归一化下列明确的非诊断机器字段：

1. **允许掩码**（严格按以下顺序全局替换，避免互相吞噬）：
   - 用户主目录路径前缀：`/(?:home|Users)/[A-Za-z0-9._-]+/` → `/<HOME>/`
   - 时间戳（如 `2023-11-18 18:31:08`、`18:31:08.123`）：`\b(?:\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:\.\d+)?|\d{2}:\d{2}:\d{2}(?:\.\d+)?)\b` → `<TS>`
   - 纯耗时字符串（如 `12.345 s`、`823ms`、`5m 4s`）：`\b\d+(?:\.\d+)?\s*(?:ms|secs?|s|m\s+\d+s)\b` → `<DUR>`
   - 临时进程号：`pid:\s*\d+` → `pid: <PID>`；`daemon-\d+` → `daemon-<PID>`
   - 十六进制内存地址：`\b0x[0-9a-fA-F]+\b` → `<HEX>`
   - 最后合并多余首尾与连续空白。
2. **严格原样保留（禁止掩码）**：
   - 所有**版本号**（`java-8`、`java-11`、`java-17`、`1.8.0`、`2.6.12`、`7.5.1`、`8.4`）；
   - 所有**命令名与工具名**（`'command 'git''` vs `'/bin/javadoc'`）；
   - 所有**Gradle 任务名**（`:checkstyleNohttp`、`:buildSrc:compileJava`、`:javadoc`、`:compileKotlin`、`:test`）；
   - 所有**异常类名、退出码**（`exit value 128`、`exit value 137`、`error=2`）与**源码/测试文件名**。
3. **对照单测要求**：`tests/test_slice_and_diagnose.py` 必须包含至少 1 项对照测试，验证 `normalize_error_line` 保持 `JDK 8 != JDK 17` 及 `'command 'git'' != 'command '.../javadoc''`，而模拟 `Drain` 的宽数值掩码会把版本掩成相同模板。

---

## 4. 多成功参照确定性择优规则

对每个 OS，从 2023 年 `./gradlew build` 的成功构建中按固定优先级唯一择定参照（已在 [reference_manifest.csv](../data/reference_manifest.csv) 锁定）：
1. 实际执行 `233 actionable tasks: 233 executed`（零 `UP-TO-DATE` / `FROM-CACHE` / `SKIPPED`）；
2. 与失败构建同 OS；
3. 独立、零失败会话（`F = 0`）且未在构建前额外手动安装 `git` 改变默认 VM 环境；
4. 仍并列时按参与者编号字典序最小唯一选定（`centos → I1`，`opensuse → I6`，`ubuntu → I1`）。

参照日志自身的 `git` / build scan 噪声**有意保留**在 `S_succ` 中：它们正是 M1 要过滤的模板来源，因此参照不必“干净”；判断参照是否合格只看构建结果 `F = 0` 与任务执行状态。

---

## 5. `M0 / M1` 算法、空状态与两步拆账口径

- **`M0`（无参照末条）**：若 `C_fail` 为空 → `m0_status = no_candidates_in_fail`；否则取 `C_fail[-1]`（`m0_status = selected`）。
- **`M1`（成功参照消噪末条）**：从对应 OS 参照提取归一化模板集合 `S_succ`；计算 `C_remain = [c for c in C_fail if c.norm not in S_succ]`。
  - 若 `C_fail` 为空 → `m1_status = no_candidates_in_fail`；
  - 若 `C_fail` 非空且 `C_remain` 为空 → `m1_status = empty_after_filter`（**禁止回退到 `M0`**）；
  - 否则取 `C_remain[-1]`（`m1_status = selected`）。
- **关键量定义**：
  - `last_cand_in_ref`：`C_fail` 非空且 `C_fail[-1].norm ∈ S_succ` 时为 `True`；与 M1 是否 `selected` 无关。
  - `shell_line_trap`：M1 文本包含 `Javadoc generation failed`、`Compilation error. See log for more details`、`There were failing tests. See the report at:` 任一即为 `True`；仅作“同错”的诊断备注，不改变 `outcome_class`。
  - `E_gold`：`data/locked_evidence_chunxue.jsonl` 每行字段为 `case_id, split, participant, os, symptom_category, verified_root_cause, verifiable, gold_raw_lines, evidence_note`；`verifiable=true` 时 `gold_raw_lines` 非空且每行都落在该调用闭区间内，`false` 时为空。
  - 命中判定：M0/M1 选中的候选 `raw_line_no ∈ gold_raw_lines` 即命中；归一化文本仅用于 `S_succ` 过滤与展示，不替代行号归属。
- **两步拆账与正交评估**：
  1. `outcome_class`（主列）：`错→对`（M0 未命中、M1 命中）/ `对→错`（M0 命中、M1 未命中）/ `同对`（均命中）/ `同错`（均未命中，附 `shell_line_trap` 与 `last_cand_in_ref`）/ `无法确认`（`verifiable=false`；或 M0 无候选，此时 M1 同为无候选，无从比较）。边界：M0 有候选而 M1 为 `empty_after_filter` 时，视为 M1 未命中，按 `对→错` 或 `同错` 记，不得回退 M0。
  2. `gold_in_candidates`（Step 1 · 抽取是否漏检）：按 `gold_raw_lines` 中被捕获的比例分 `all_captured` / `partial_captured` / `none_captured` / `n_a_unverifiable`（gold 不可验证时）。
  3. `gold_dropped_by_ref`（Step 2 · 参照误删）：仅对**已捕获**的 gold 行计——`none_dropped` / `partial_dropped` / `all_dropped`（已捕获的 gold 行全部被模板过滤）/ `n_a`（gold 不可验证，或 Step 1 未捕获任何 gold 行）。
  4. 辅助观测列：`filtered_noise_lines` = `C_fail` 中 `norm ∈ S_succ` 且不属于 gold 的候选数（gold 不可验证时按 `norm ∈ S_succ` 计数）；`eval` 与 `dev_probe` 严格分表汇总。

---

## 变更记录

- **v1.1**（2026-12-01）：修正 §2 `^> (?:...)` 规则末尾多余的单引号与死分支——此前 `> Could not ...` 与 `> Javadoc generation failed ...` 均不会命中，`dev_probe` 复跑恢复 G1 报告的 `|C_fail| = 7/7/1`、`M1 = L4978/L1230`；§1 明确 `raw_line_no` 采用 `bytes.splitlines()` 序号并给出清洗顺序；§3 补全归一化顺序与精确正则；§4 说明参照噪声保留的用意；§5 补齐 `last_cand_in_ref`、`shell_line_trap`、`E_gold`、命中与空状态定义。
- **v1.0**：基于 3 例 `dev_probe` 与 3 份参照的初稿。
