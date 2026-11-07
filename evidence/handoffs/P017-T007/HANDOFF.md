# P017-T007 交接包 — S2 最短漂移见证与最早分叉帧

> 任务：T007 最短漂移见证（§5.6：最短前缀 → id 字典序 → 最早不同边界；最终 §7.5 状态为结果比较状态）
> Base commit：`6ce19f3`（T006，`git log` 实测 `6ce19f3712754b30bf019260ef9a9a577431d140`）
> 结果 commit：见 `result_commit.txt`（T007 工作 commit；另见末尾“结果 commit 说明”）
> 日期：2026-11-07；施工员：T007（全新会话）；S2 第二张卡。

## 完成项

- [x] `src_py/frameshift/witness.py` 由 5 行空桩替换为完整实现（PROJECT_BOOK §5.6 / §7.5），严格镜像冻结的 TypeScript BigInt Oracle `web/oracle/timecodeOracle.ts` `analyzeEditList` 的 witness 循环：
  - 常量 `AMBIGUOUS` / `UNAMBIGUOUS_WITHIN_MODEL` / `NO_VALID_HYPOTHESIS` / `INVALID_INPUT` / `BOUNDED_INCOMPLETE` / `SUBFRAME_BOUNDARY_DIVERGENCE` / `SEGMENT_LIMIT_EXCEEDED` / `TARGET_RATE_REQUIRED` / `MAX_SEGMENTS = 500`。
  - `fraction_str(Fraction)`：规范化 `"numerator/denominator"`（整数也带 `/1`），唯一形式。
  - `SegmentTimelineResult` / `HypothesisTimelineResult`：每段源 in/out 画面帧索引、画面帧数、精确秒数、累计目标帧坐标（逐段 `target_frame_coordinate` 累加）、`off_grid`；`to_dict()` 与 Oracle 逐键同序同值。
  - `ShortestWitness`：最短前缀 `k`、分叉 segment id、两个假设 id、两侧精确累计边界（Fraction）、精确差值、`first_different_picture_frame`、亚帧标志；`to_dict()` 与冻结 fixture 的 witness 字典逐字段相同。
  - `evaluate_hypothesis(hypothesis, segments, target)`（严格版：某段在该假设下解析失败即原样抛出 T002/T004 错误）与 `evaluate_hypotheses(...)`（逐假设排除：解析失败的假设被剔除并记录其 error code，不中断其他假设；返回 results / valid_ids（字典序）/ excluded / first_error_code）。
  - `find_shortest_witness(results, hypothesis_ids=None)`：最短前缀外层循环 → id 字典序假设对 → 该段最早不同边界；分叉条件为源帧（in/out/帧数）或累计边界任一不同；`first_different` 三分支与 Oracle 逐字一致：边界均为整数帧且不同 → `min(floor(a), floor(b))`；边界一致但源帧不同 → `min(in_a, in_b)`；仅亚帧不同（两 floor 相等、边界不等）→ `subframe_boundary_divergence=True` 且 `first_different_picture_frame=None`，不伪造整数帧号。
  - `determine_status(results)`：最终 §7.5 状态——全部存活假设结果逐字段相同 → `UNAMBIGUOUS_WITHIN_MODEL`，否则 `AMBIGUOUS`。**不使用 T006 的候选数量 status 当最终状态**（见下）。
  - `analyze_witness(declarations, segments, target_timeline_rate=None)`：高层入口。declarations 可为 dict / `Declarations` / `EnumerationResult` / `Hypothesis` 列表；target 未传时取 declarations 自带的 `target_timeline_rate`，缺失或不支持报 `InvalidWitnessError`（code `TARGET_RATE_REQUIRED`）。>500 段 → `BOUNDED_INCOMPLETE` / `SEGMENT_LIMIT_EXCEEDED`；枚举 0 假设 → `NO_VALID_HYPOTHESIS` / `DECLARATION_CONFLICT`；全部假设解析失败 → `INVALID_INPUT` + 首个解析错误码；其余情况按结果比较定状态，仅 `AMBIGUOUS` 时给出 witness。
  - 全部整数 / `Fraction`；源码无 inexact decimal 真值（有测试扫描 `float(`/`round(`）；不读真实视频、不联网、产品运行时 0 模型调用；无 score/rank/probability；不挑“最可能”假设。连续性断言不由本模块重算（T005 `classify_assertions` 的职责），witness 只比较帧位置与时间线边界。
- [x] 测试：`tests/python/test_witness.py`（**44 个测试方法**），全部通过。
  - §7.1 23.976 vs 24 一小时：witness 即项目书 §6.3 示例对（`24/1|NDF|HALF_OPEN` vs `24000/1001|NDF|HALF_OPEN`），边界 `86400000/1001` vs `86400/1`，差值 `86400/1001`，首个不同帧 86313。
  - DF vs NDF 一小时：差值 108 帧，首个不同帧 107892（FS-026）。
  - 端点差异：CLOSED 51 vs HALF_OPEN 50，差值 1，首个不同帧 50（FS-027）；59.94 pair 下 CLOSED 多一对 = 2 画面帧，差值 2，首个不同帧 100。
  - 多段最短前缀：FS-028 第 1 段一致、第 2 段分叉（前缀 2，2698 vs 2700，差值 2）；同前缀下字典序最小的分叉对获胜；加第 3 段不改变前缀 2。
  - 结果一致仍判 `UNAMBIGUOUS_WITHIN_MODEL`（关键修正点）：DF vs NDF 在首分钟内无 drop 边界时结果完全相同，2 个候选仍判 UNAMBIGUOUS、无 witness；空段列表 14 个候选同样 UNAMBIGUOUS。
  - 亚帧分歧：24 fps 1 帧（`1000/1001`）vs 25 fps 1 帧（`960/1001`），两 floor 均为 0，差值 `40/1001`，`subframe_boundary_divergence=True`，`first_different_picture_frame=None`。
  - 仅源帧分歧：23.976 与 29.97 一小时累计边界同为 `86400/1`，但源 out 帧 86400 vs 108000，差值 `0/1`，首个不同帧 `min(in)=0`。
  - 假设排除：DF 跳过标签 `00:01:00;00` 在 DF 下解析失败被排除、NDF 存活 → 1 个有效假设、UNAMBIGUOUS、witness 为空；严格版 `evaluate_hypothesis` 原样抛出 `INVALID_TIMECODE`。
  - `NO_VALID_HYPOTHESIS`（23.976+DF）、`INVALID_INPUT`（全假设解析失败：FF=99；59.94 full-frame 标签 → `UNSUPPORTED_59_94_FULL_FRAME_PROFILE`）、`BOUNDED_INCOMPLETE`（501 段）、500 段允许、目标速率缺失/不支持报 `TARGET_RATE_REQUIRED`、畸形 segment 报 `InvalidWitnessError`。
  - 确定性：两次 `analyze_witness` 的 `to_dict()` 完全相等；接受 `EnumerationResult` 与 `Hypothesis` 列表直接输入，结果与 dict 声明一致；单假设永无 witness（证明 witness 是假设比较，不是普通转换）。
  - OFF_GRID：FS-029 单帧 24 fps 在 23.976 目标上为 `1000/1001`，`off_grid=True`，不舍入。
- [x] 冻结 fixture 三方对照：`evidence/handoffs/P017-T007/oracle-crosscheck.py`（构建冻结 Oracle → `node cli.js --all` → Python 重算 → 三方比对），**40/40 PASS（python == live Oracle == frozen expected）**，覆盖状态、假设数、假设 id 顺序、error_code、warnings、逐假设结果、shortest witness。FS-012/013/015 的 error_code 使用 T003 已记录的 S0 映射（Oracle `INVALID_DF_LABEL` ↔ Python `InvalidTimecodeError` / `INVALID_TIMECODE`，见 `evidence/s0/oracle-report.md` §6 与 `__main__.py` 黑盒处理；witness 原样传播冻结 T002 错误码，不做重映射——见已知限制 §1）。
- [x] 全量回归：`PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` → **219/219**（T006 完成后的 175 个仍通过 + 本卡 44 个）。
- [x] S0 回归：`verify-fixtures` 仍为 **40/40**（FS-001…FS-040 未改动）。

## 未完成项

- 无。T007 卡片的全部输出与完成定义均已达成（结果包含两个假设、最短前缀、最早不同边界、两侧精确帧坐标、差值和亚帧状态；23.976 vs 24 一小时、DF vs NDF、端点差异、多段最短前缀样例均有证据）。
- 不属本卡：T008 规范化与 SHA-256（见“下一任务 T008 的依赖”）；T007 未实现 `analyze.py` / `canonical.py` / API / UI。
- 停止条件复核（本卡即“最短漂移见证”本身）：已复核通过——witness 不是普通时间码转换：单假设永无 witness（测试锁定）；witness 的选择、差值与首个不同帧均来自多假设逐段结果比较；`find_shortest_witness` 与 `determine_status` 均以比较结果为输入。未出现退化，无需停下。

## 修改文件

```text
M  src_py/frameshift/witness.py
A  tests/python/test_witness.py
A  evidence/handoffs/P017-T007/            (本交接包)
```

完整清单见 `changed_files.txt`；逐文件 SHA-256 见 `SHA256SUMS.txt`（实现 / 测试 / 对照脚本）。
未改动：`src_py/frameshift/rates.py`、`timecode.py`（T002）、`intervals.py`（T004）、`continuity.py`（T005）、`hypotheses.py`（T006）、`web/oracle/**`（T003 Oracle）、`web/src/**`（UI）、`tests/fixtures/FS-*.json`（冻结）。

## 验收命令与真实结果

执行目录 `/home/hatch/workspace/p017-frameshift/`；退出码见 `exit_codes.txt`。

| # | 命令 | 退出码 | 真实结果 |
|---|---|---|---|
| 1 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_witness*.py" -v` | 0 | `Ran 44 tests — OK` |
| 2 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` | 0 | `Ran 219 tests — OK`（含 T006 完成后的 175 个） |
| 3 | `PYTHONPATH=src_py python3 evidence/handoffs/P017-T007/oracle-crosscheck.py` | 0 | `oracle-crosscheck: 40/40 witness fixtures pass` |
| 4 | `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` | 0 | `verify-fixtures: 40/40 fixtures pass` |

关键证据行（命令 3，节选）：

```text
FS-025: PASS status=AMBIGUOUS count=7 witness={"prefix_segment_count": 1, "segment_id": "C001", "hypothesis_a": "24/1|NDF|HALF_OPEN", "hypothesis_b": "24000/1001|NDF|HALF_OPEN", "timeline_boundary_a": "86400000/1001", "timeline_boundary_b": "86400/1", "delta_target_frames": "86400/1001", "first_different_picture_frame": 86313, "subframe_boundary_divergence": false}
FS-026: PASS status=AMBIGUOUS count=2 witness={"prefix_segment_count": 1, "segment_id": "C001", "hypothesis_a": "30000/1001|DF|HALF_OPEN", "hypothesis_b": "30000/1001|NDF|HALF_OPEN", "timeline_boundary_a": "107892/1", "timeline_boundary_b": "108000/1", "delta_target_frames": "108/1", "first_different_picture_frame": 107892, "subframe_boundary_divergence": false}
FS-027: PASS status=AMBIGUOUS count=2 witness={"prefix_segment_count": 1, "segment_id": "C001", "hypothesis_a": "30000/1001|NDF|CLOSED", "hypothesis_b": "30000/1001|NDF|HALF_OPEN", "timeline_boundary_a": "51/1", "timeline_boundary_b": "50/1", "delta_target_frames": "1/1", "first_different_picture_frame": 50, "subframe_boundary_divergence": false}
FS-028: PASS status=AMBIGUOUS count=2 witness={"prefix_segment_count": 2, "segment_id": "C002", "hypothesis_a": "30000/1001|DF|HALF_OPEN", "hypothesis_b": "30000/1001|NDF|HALF_OPEN", "timeline_boundary_a": "2698/1", "timeline_boundary_b": "2700/1", "delta_target_frames": "2/1", "first_different_picture_frame": 2698, "subframe_boundary_divergence": false}
FS-029: PASS status=UNAMBIGUOUS_WITHIN_MODEL count=1 witness=null
```

## 日志位置

本包内：

- `stdout.log` / `stderr.log`：命令 1 的完整输出（unittest `-v` 明细写在 stderr，stdout 为空——这是 unittest 的真实行为，不是日志缺失）。
- `stdout-full.log` / `stderr-full.log`：命令 2 的完整输出（同上）。
- `exit_codes.txt`：四个命令的退出码（均为 0）。
- `oracle-crosscheck.log` / `oracle-crosscheck.stderr.log`：命令 3 的输出。
- `verify-fixtures.log` / `verify-fixtures.stderr.log`：命令 4 的输出。
- `oracle-crosscheck.py`：命令 3 的可复跑脚本。
- `test_summary.json`：测试计数汇总。
- `SHA256SUMS.txt`：实现 / 测试 / 对照脚本文件的 SHA-256（`result_commit.txt` 除外，见下）。

## 已知限制

见 `known_limits.md`（要点：跳过 DF 标签的 error_code 为 T002/Oracle 既有命名分歧，witness 原样传播 T002 码；`first_different` 在“边界一致但源帧不同”分支取 `min(in_a, in_b)`，与 Oracle 逐字一致；`analyze_witness` 的畸形输入报异常而非返回 `INVALID_INPUT` 状态；59.94 pair 的 `PAIR_RESOLUTION_LIMIT` / `OFF_GRID` 语义由 T002 层决定；Windows 实测仍为 `NOT_TESTED`）。

## 失败回退点

- 回退：`git revert <result commit>` 或 `git reset --hard 6ce19f3`（T006 base commit），即恢复 T006 冻结状态；本卡未创建分支，工作在一个 commit 内（另加一个仅记录 hash 的打包 commit，见下）。
- 回退后 `witness.py` 恢复为 5 行空桩，测试与交接包一并消失；T006 的 175 个测试与 40/40 fixtures 不受影响（回退点即 base commit 的实测状态）。
- 不得降级成普通转换器：本卡的回退即整体回到 T006 状态；任何部分修复都不得去掉假设比较而只保留单假设转换并继续发布。

## 下一任务 T008 的依赖

- T008（规范化输出与 SHA-256）可直接使用本卡冻结的接口：
  - `frameshift.witness.analyze_witness(declarations, segments, target_timeline_rate=None) -> WitnessAnalysis`（declarations 为 dict / `Declarations` / `EnumerationResult` / `Hypothesis` 列表；target 未传时取 declarations 自带的 `target_timeline_rate`；畸形声明/segment/target 报 `InvalidWitnessError`，code `INVALID_WITNESS_INPUT` 或 `TARGET_RATE_REQUIRED`）
  - `frameshift.witness.WitnessAnalysis`：`.status`（最终 §7.5 状态：`AMBIGUOUS` / `UNAMBIGUOUS_WITHIN_MODEL` / `NO_VALID_HYPOTHESIS` / `INVALID_INPUT` / `BOUNDED_INCOMPLETE`）、`.error_code`（`DECLARATION_CONFLICT` / 首个解析错误码 / `SEGMENT_LIMIT_EXCEEDED` / None）、`.hypothesis_count`（存活假设数）、`.valid_hypothesis_ids`（字典序元组）、`.excluded_hypotheses`（`(hypothesis_id, error_code)` 元组）、`.results`（`{id: HypothesisTimelineResult}`）、`.shortest_witness`（`ShortestWitness | None`，仅 `AMBIGUOUS` 时非空）、`.warnings`；`.to_dict()` 为 §6.3 形状的摘要（含逐假设 `results` 与 witness dict）
  - `frameshift.witness.HypothesisTimelineResult`：`.hypothesis_id`、`.segments`（`SegmentTimelineResult` 元组，输入顺序）、`.total_picture_frames`、`.total_duration_seconds`（Fraction）、`.final_target_boundary`（Fraction）；`.to_dict()` 与 Oracle / 冻结 fixture 的 `results[id]` 逐字段相同
  - `frameshift.witness.SegmentTimelineResult`：`.id`、`.source_in_picture_frame`、`.source_out_picture_frame`、`.picture_frames`、`.duration_seconds`（Fraction）、`.cumulative_target_boundary`（Fraction）、`.off_grid`；`.to_dict()` 的分数为规范化 `"n/d"` 字符串
  - `frameshift.witness.ShortestWitness`：`.prefix_segment_count`、`.segment_id`、`.hypothesis_a`、`.hypothesis_b`、`.timeline_boundary_a/b`（Fraction）、`.delta_target_frames`（Fraction）、`.first_different_picture_frame`（`int | None`，亚帧时为 None）、`.subframe_boundary_divergence`（bool）；`.to_dict()` 与 Oracle / 冻结 fixture 的 `shortest_witness` 逐字段相同
  - `frameshift.witness.evaluate_hypothesis(hypothesis, segments, target)`（严格版，解析失败原样抛 T002/T004 错误）与 `evaluate_hypotheses(hypotheses, segments, target)`（→ `(results, valid_ids, excluded, first_error_code)`，解析失败的假设被排除）
  - `frameshift.witness.find_shortest_witness(results, hypothesis_ids=None)`（§5.6 顺序：最短前缀 → id 字典序 → 最早不同边界；<2 个假设或无段时返回 None）与 `determine_status(results)`（结果比较状态）
  - `frameshift.witness.fraction_str(Fraction)`（规范化 `"n/d"`）、`InvalidWitnessError`（`.code` 为 `INVALID_WITNESS_INPUT` 或 `TARGET_RATE_REQUIRED`）、常量 `AMBIGUOUS` / `UNAMBIGUOUS_WITHIN_MODEL` / `NO_VALID_HYPOTHESIS` / `INVALID_INPUT` / `BOUNDED_INCOMPLETE` / `SUBFRAME_BOUNDARY_DIVERGENCE` / `SEGMENT_LIMIT_EXCEEDED` / `TARGET_RATE_REQUIRED` / `MAX_SEGMENTS == 500`
- T008 注意：
  - **最终 §7.5 状态以 `WitnessAnalysis.status` 为准**，不要再用 T006 `EnumerationResult.status`（候选数量状态）当最终状态；多候选结果一致时是 `UNAMBIGUOUS_WITHIN_MODEL`（本卡测试锁定：DF vs NDF 首分钟内一致、空段列表 14 候选一致）。
  - `shortest_witness` 为 None 时输出 JSON 的 `shortest_witness` 字段应为 null（Oracle 形状）；`first_different_picture_frame` 为 None 时 likewise 为 null，不要填 0 或伪造帧号。
  - `WitnessAnalysis.to_dict()` 的 `results` 已含规范化分数串，可直接作为 canonical 输入；`run_hash` 的输入不得混入 wall-clock 时间、随机 ID 或 UI 状态（T008 卡片要求）。
  - 全部分析输入（declarations / segments / target）均已在 `analyze_witness` 内校验；T008 的 canonical 层只需对 `WitnessAnalysis.to_dict()` 做稳定排序与哈希，不要重新解释分数串。
- T008 验收仍用 `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_canonical*.py" -v`；全量回归须保持 219 个测试通过。

## 结果 commit 说明

一个文件无法包含其自身所在 commit 的 hash（hash 定点问题：commit hash 由包含该文件的 tree 决定），因此本卡不用 `amend`（T004 的做法会使 `result_commit.txt` 变成 amend 前的旧 hash）。实际做法是两个 commit，不做任何 amend：

1. **T007 工作 commit**（消息即任务要求的格式，含真实测试数）：包含 `witness.py`、测试文件与除 `result_commit.txt` 外的全部交接包文件。其 hash 即 `result_commit.txt` 所填之值，也是本 HANDOFF 所述“结果 commit”。
2. **打包 commit**（仅新增 `result_commit.txt`，消息 `T007: record result commit hash`）：最终 HEAD；除该文件外不改任何内容。

`result_commit.txt` 因此命名的是包含全部 T007 实现与证据的工作 commit（在 `git log` 中可见，是最终 HEAD 的父 commit），而非一个被 amend 替换掉的旧 hash。两个 hash 均记录在 `result_commit.txt` 的注释行与本节，`git log --oneline -3` 可核对。
