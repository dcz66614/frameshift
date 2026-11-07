# P017-T007 已知限制

## 1. 跳过 DF 标签的 error_code：T002 与 Oracle 的既有命名分歧（非本卡引入）

- 现象：FS-012 / FS-013 / FS-015（DF 下被跳过的标签 `00:01:00:00` / `00:01:00:01`）的冻结期望与 live Oracle 的 `error_code` 是 `INVALID_DF_LABEL`，而 Python 侧 `analyze_witness` 返回 `INVALID_TIMECODE`。
- 根因：冻结的 T002 `timecode.py` 对被跳过的 DF 标签 raise `InvalidTimecodeError`（code `INVALID_TIMECODE`）；Oracle 对同一条件用 `INVALID_DF_LABEL`。这是 T003 已记录的 S0 映射（`evidence/s0/oracle-report.md` §6：“错误码映射（Oracle ↔ Python 黑盒信号）：`INVALID_DF_LABEL` ↔ `InvalidTimecodeError`”），`__main__.py` 的黑盒检查也是按异常类型而非 code 字符串比对的。
- 本卡处理：`witness.py` 原样传播冻结 T002 的错误码（`evaluate_hypotheses` 取 `getattr(exc, "code", None)`），不做重映射——重映射需要 witness 重新解析标签以区分“跳过 DF 标签”与“其他非法标签”，那等于重写 T002 parser，违反本卡“只比较结果，不重写 timecode parser”的约束，且会擅自改变 T002 冻结契约。`oracle-crosscheck.py` 仅在 error_code 字段比对时应用上述 S0 映射（`ERROR_CODE_EQUIVALENTS`），其余字段仍逐字比对；40/40 是在该映射下的结果，映射本身在脚本与本文件写明。
- 影响：仅限 error_code 字符串；状态（`INVALID_INPUT`）、假设排除、witness 缺失在三方完全一致。若 T008/T009 的 API 层需要对外输出 Oracle 风格的 `INVALID_DF_LABEL`，应在 analyze 层做一次显式映射并登记，不应由 witness 悄悄改写。

## 2. `first_different_picture_frame` 在“边界一致但源帧不同”分支的语义

- Oracle 规则（`timecodeOracle.ts`）：边界相等但源帧不同时，`firstDifferent = min(in_a, in_b)`。本卡逐字复现（例如 23.976 与 29.97 一小时累计边界同为 `86400/1`，首个不同帧为 `min(0, 0) = 0`）。
- 注意：当两侧 `source_in` 相等时该值就是共同的 in 帧——它标记的是“源帧开始分叉的位置”，不是 out 帧差本身。T008/T010 在展示时应按此语义说明，不要把它解读为“第 0 帧就是错的帧”。

## 3. 畸形输入报异常，而非返回 `INVALID_INPUT` 状态

- `analyze_witness` 对畸形输入（缺失 hint 键、非 dict 的 declarations、缺失 id/source_in/source_out 的 segment、缺失/不支持的 target 速率）raise `InvalidWitnessError`（code `INVALID_WITNESS_INPUT` / `TARGET_RATE_REQUIRED`），而不是返回一个 `INVALID_INPUT` 的 `WitnessAnalysis`。这与 T006（结构畸形报 `InvalidDeclarationError`）一致：结构畸形是调用方 bug，语义失败（全部假设解析失败）才是 `INVALID_INPUT` 状态。
- T008 的 analyze 层需要在入口处捕获 `InvalidWitnessError` 并映射为 `INVALID_INPUT` 输出（如需），不要指望 `analyze_witness` 永远返回对象。

## 4. `PAIR_RESOLUTION_LIMIT` / `OFF_GRID` 由 T002 层决定

- witness 不实现 59.94 pair 分辨率判断：奇数画面帧边界、OFF_GRID 坐标均由 T002 `target_frame_coordinate` / `picture_frame_index_to_timecode` 的既有语义决定；witness 只如实报告 `off_grid`（累计边界分母 ≠ 1）与精确分数，不做四舍五入。FS-030（59.94 pair 奇数边界）在 witness 层表现为单假设 `UNAMBIGUOUS_WITHIN_MODEL`、witness 为 null，与 Oracle 一致。

## 5. 连续性断言不在 witness 内

- `analyze_witness` 不接受、不分类 continuity assertions；连续性诊断仍由 T005 `classify_assertions` 按假设逐个分类，T008 的 analyze 层负责把两者拼成 §6.3 完整输出。本卡测试的 FS-025–029 均无 continuity assertions；FS-031–036 的 continuity 部分由 T005 的 fixture 测试覆盖，未在本卡重复。

## 6. 性能与边界（未实测上限）

- witness 是 O(前缀 × 假设对) 的朴素比较（最多 14 假设、500 段，`find_shortest_witness` 在首个分叉处即停，`determine_status` 比较全部结果的 `to_dict()`）。500 段单假设的测试通过，但未做 500 段 × 14 假设的性能计时；§10 的 P95 目标（500 段 ≤ 2s）留给 T012 实测。
- `determine_status` 用 `to_dict()` 逐字段比较，含分数串；与 Oracle 的 `canonicalJson` 比较等价（40/40 三方对照已覆盖）。

## 7. Windows 实测仍为 `NOT_TESTED`

- 本卡全部验收在 Muse 云 VM（Linux，python3）上运行；Windows 11 实测按项目书仍为未测状态，由 T012 负责。
