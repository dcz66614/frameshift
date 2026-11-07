# P017-T006 已知限制（known_limits.md）

## 1. `EnumerationResult.status` 是候选数量状态，不是最终 §7.5 分析状态

`enumerate_hypotheses` 返回的 `status` 按候选数量判定：0 → `NO_VALID_HYPOTHESIS`，
1 → `UNAMBIGUOUS_WITHIN_MODEL`，≥2 → `AMBIGUOUS`。项目书 §7.5 的最终分析状态
还要求比较各候选的**计算结果**是否不同：多个候选仍可能在所有帧位置与时间线
边界上完全一致（例如 DF vs NDF 标签从未跨过 drop 边界的短片段），此时最终
状态应为 `UNAMBIGUOUS_WITHIN_MODEL`，而不是 `AMBIGUOUS`。该结果比较属于 T007
（最短漂移见证）/ analyze 层，本卡不越权判定。本卡使用的 7 个 fixture
（FS-017/018/019/025/026/027/038）上两者恰好一致——FS-025/026/027 的多候选
结果确实不同，FS-038 恰好 1 个候选，FS-017/018/019 恰好 0 个——因此 fixture
测试与 Oracle 对照中的状态等式对这些用例是精确的，不是一般恒等式。
`hypotheses.py` 模块 docstring 与 `test_hypotheses_fixtures.py` 头部均已注明。

## 2. 显示名速率提示会被规范化为标准 rate id（与 Oracle 的严格行为有差异）

Python 核心的速率键约定（T002 `rates.get_profile`）接受显示名（`"29.97"`）
并规范化为 `"30000/1001"`；本卡 `Declarations.from_dict` 沿用该约定。
独立 Oracle 的 `enumerateHypotheses` 只接受精确 rate id，显示名提示会得到
0 假设（`DECLARATION_CONFLICT`）。冻结 fixtures 一律使用 rate id，因此
T012 的 fixture 对照不受影响；若将来输入允许显示名，analyze 层应在调用
Oracle 对照前先规范化，或以 Python 侧为准。本卡在 `Declarations.from_dict`
docstring 中记录了这一差异。

## 3. 分隔符提示只扫描 segments 的 source_in / source_out

与 Oracle `analyzeEditList` 完全一致：`SEPARATOR_STYLE_MISMATCH` 只检查
各 segment 的 `source_in` / `source_out` 标签，不检查
`continuity_assertions` 的标签。断言标签的分隔符与候选模式不一致时，
由 T005 的 `classify_assertions` 按该假设解析（`;` 标签在 NDF 下仍可解析，
只是风格提示），不产生额外警告。

## 4. 逐候选 `separator_mismatch` 标志比顶层 warnings 更宽

顶层 `warnings` 只有在声明**显式**为 NDF 且标签含 `;` 时才包含
`SEPARATOR_STYLE_MISMATCH`（Oracle 规则）。逐候选的
`Hypothesis.separator_mismatch` 则对**任何** NDF 候选、只要任一标签含 `;`
就置 True，即使 mode hint 是 `UNKNOWN`（此时 `;` 与 DF 候选一致、与 NDF
候选不一致，标记的是候选层面的事实，不删除候选）。UI（T010）展示时应
区分“声明冲突警告”与“候选提示标记”两种含义。

## 5. 未知提示值按冲突处理，不抛异常

`source_rate_hint="30/1"`、`timecode_mode_hint="XX"`、
`interval_convention_hint="BOTH"` 等未知**值**不报 `INVALID_DECLARATION`，
而是得到 0 假设 + `NO_VALID_HYPOTHESIS` / `DECLARATION_CONFLICT`（与
Oracle 对未知值的处理一致）。只有**结构**畸形（非 dict、缺 hint 键、
hint 不是字符串、segments 不是 dict 列表）才抛 `InvalidDeclarationError`
（code `INVALID_DECLARATION`）。调用方需区分这两种失败。

## 6. T005 交接登记的边缘语义张力未动

`0 < actual < expected` 时 Oracle 落入 `ACTUAL_FRAME_GAP` 且 missing 为负、
与项目书 §5.7 字面“大于”表述的张力（T005 `known_limits.md` §1）仍登记
供 T013 复核。本卡未改 `continuity.py` 与 Oracle，只按冻结行为实现 T006；
假设枚举本身不依赖该分类路径（见 HANDOFF“下一任务 T007 的依赖”）。

## 7. Windows 实测仍为 `NOT_TESTED`

本卡全部验收在 Muse 云端 Linux VM（python3）上运行；Windows 行为按
IMPLEMENTATION_PLAN §10 仍标记 `NOT_TESTED`。
