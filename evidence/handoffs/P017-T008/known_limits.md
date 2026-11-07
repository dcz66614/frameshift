# P017-T008 已知限制

## 1. 缺 hint 键：Python 与 Oracle 的状态分歧（按 T008 任务指令，有意为之）

- 现象：declarations 缺少 `source_rate_hint` / `timecode_mode_hint` / `interval_convention_hint` 键时，Oracle 的 `enumerateHypotheses` 会把缺失值当作“无候选匹配”，报告 `NO_VALID_HYPOTHESIS` / `DECLARATION_CONFLICT`；而 Python 的 `analyze()` 报告 `INVALID_INPUT` / `INVALID_DECLARATION`。
- 根因：T008 任务卡明确要求“畸形输入（缺 hint/segment 字段、target 缺失/不支持）时 witness 层报 `InvalidWitnessError`……你的 analyze 入口必须捕获并映射为 `INVALID_INPUT` 状态”。`Declarations.from_dict`（T006 冻结）对缺键 raise `InvalidDeclarationError`，`analyze()` 按任务指令把它映射为 `INVALID_INPUT`，而不是改写 T006 的枚举语义去迁就 Oracle。
- 影响：仅限缺键这一畸形输入；未知 hint *值*（如 rate `"30/1"`）两侧仍一致为 `NO_VALID_HYPOTHESIS` / `DECLARATION_CONFLICT`。40 个冻结 fixtures 均无缺键，不受影响。T009 对外输出时如需 Oracle 风格，应在 API 层显式说明，不要悄悄改写。

## 2. Schema 不匹配的 error_code 沿用 Oracle 的冻结写法

- `doc["schema"] != "frameshift.edit-list/v1"`（含缺失）时 `analyze()` 返回 `INVALID_INPUT` / `INVALID_TIMECODE`——这是 Oracle `analyzeEditList` 该分支的原样 code，不是笔误。本卡逐字复现，不发明新 code。

## 3. Target 速率必须是规范 rate id（Oracle 规则），显示名不接受

- `target_timeline_rate` 必须是 `"24000/1001"`、`"24/1"`、`"25/1"`、`"30000/1001"`、`"60000/1001"` 之一；显示名如 `"29.97"` 在 target 门被拒绝（`INVALID_INPUT` / `TARGET_RATE_REQUIRED`），即使 T006 会把 rate *hint* 里的 `"29.97"` 规范化为 `"30000/1001"`。这是 Oracle 的精确 id 成员检查，不是 Python 的 `get_profile` 显示名查找。冻结 fixtures 全部使用规范 id，不受影响。

## 4. run_hash 覆盖的是语义规范化输入，不是原始字节

- 两份输入若规范化后语义相同则 hash 相同：rate hint `"29.97"` 与 `"30000/1001"` hash 相同；dict 键顺序不同 hash 相同；`source_kind` / `title` / `notes` / fixtures 的 `expected` 块等分析不消费的字段不影响 hash；segment 的 `label` 等非契约字段同样不影响 hash。
- 这是有意设计（§7.1“run_hash 只覆盖规范化输入、算法版本和规范化结果”），不是缺陷：hash 是分析运行的 hash，不是输入文件的校验和。若 T011 需要文件级校验，应另算文件 SHA-256，不要复用 `run_hash`。

## 5. Python 分析输出是 §6.3 / Oracle 字段的超集

- `analyze()` 的输出包含 §6.3 示例的全部字段，外加 Oracle 的 `error_code` / `segment_count`，以及 witness 的 `excluded_hypotheses`（被剔除假设及其错误码）和 T008 的 `run_hash`。与 Oracle / 冻结期望共有的字段（status、hypothesis_count、hypothesis ids、results、shortest_witness、continuity_findings、warnings、error_code）逐字一致（40/40 fixtures 验证）；多出的三个字段不参与 Oracle 字段比对，T012 做跨语言对照时应按字段比对，不要做整个 Analysis 对象的严格相等。

## 6. 亚帧分歧见证无法仅通过 analyze() 的 hint 模型触发

- `SUBFRAME_BOUNDARY_DIVERGENCE`（`first_different_picture_frame: null`）需要一对精心挑选的假设（如 24 fps 1 帧 vs 25 fps 1 帧）；hint 模型下 rate 为 `UNKNOWN` 时字典序首对恒为 24 vs 23.976（整帧分歧），单 rate hint 又只剩同速率候选，无法在 analyze 层构造出亚帧 witness。亚帧逻辑本身由 T007 在 `find_shortest_witness` 层直接测试并锁定；T008 只保证 `analyze()` 原样透传 witness dict（`None` 保持 `null`，不填 0、不伪造帧号），40 个 fixtures 的 witness 比对覆盖了透传。

## 7. DF 跳过标签的 error_code：T002 与 Oracle 的既有命名分歧（非本卡引入）

- FS-012 / FS-013 / FS-015 的冻结期望与 live Oracle 的 `error_code` 是 `INVALID_DF_LABEL`，Python 侧 `analyze()` 返回 `INVALID_TIMECODE`（冻结 T002 的 `InvalidTimecodeError` code，原样传播，不重映射）。这是 T003 已记录的 S0 映射（`evidence/s0/oracle-report.md` §6），本卡的 40-fixture 测试与 `repeat-hash-python.py` 均在 error_code 比对时应用该映射，其余字段逐字比对。状态（`INVALID_INPUT`）、假设排除、witness 缺失在两侧完全一致。

## 8. CanonicalError 刻意不是 FrameShiftError

- `canonical.CanonicalError` 不继承 `frameshift.rates.FrameShiftError`：序列化失败（float、非字符串键）是序列化失败，不是分析输入失败，绝不能被 `analyze()` 的 `INVALID_INPUT` 映射误捕。若 `compute_run_hash` 收到含 float 的输入，它 raise 而不是静默产出一个 hash；`analyze()` 内部只对已规范化的值调用它，正常路径不会触发。

## 9. 性能与边界（未实测上限）

- `analyze()` 对 500 段 × 单假设通过（测试锁定总帧数 500），但未做 500 段 × 14 假设的性能计时；§10 的 P95 目标（500 段 ≤ 2 s）留给 T012 实测。`compute_run_hash` 是 O(文档大小) 的一次 `json.dumps` + SHA-256，无额外开销。

## 10. Windows 实测仍为 NOT_TESTED

- 本卡全部验收在 Muse 云端 Linux VM（`python3`，`PYTHONPATH=src_py`）上运行；Windows 11 实测仍为 `NOT_TESTED`，留给 T012。
