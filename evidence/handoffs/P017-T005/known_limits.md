# P017-T005 已知限制（known_limits.md）

## 1. `0 < actual < expected` 的分类：以 Oracle 冻结行为为准

项目书 §5.7 字面定义 `ACTUAL_FRAME_GAP` 为“实际画面帧差大于预期步长”。
独立 Oracle（`web/oracle/timecodeOracle.ts` `classifyContinuity`）的实现是
fall-through：`actual > 0` 且 `actual != expected` 时一律返回
`ACTUAL_FRAME_GAP`，`missing_picture_frames = actual - expected`（此时为负）。
因此实际步长小于预期步长但大于 0 的情况（例如预期 5、实际 2）也被判为
`ACTUAL_FRAME_GAP`，`missing = -3`。

本卡严格镜像 Oracle（T012 将逐字段比对 Python 与 Oracle），并在
`continuity.py` 模块 docstring 与 `test_continuity.py`
（`test_fewer_than_expected_is_oracle_gap_with_negative_missing`）中如实记录。
若终审认为应按 §5.7 字面收窄（仅 `actual > expected` 为 gap，其余单列），
需同步修改 Oracle 与 Python 两侧并更新 FS fixtures——这是规格澄清，不是
本卡施工员可自行决定的事项。已登记，供 T013 独立审查复核。

## 2. `RESOLUTION_INSUFFICIENT` 优先于 `DUPLICATE_OR_REVERSED`

Oracle 的判定顺序是：59.94 pair 奇数预期步长检查在 `actual <= 0` 检查之前。
因此同一标签对、59.94 下预期步长为奇数时，即使实际步长为 0 或负数，
分类也是 `RESOLUTION_INSUFFICIENT`（`missing=None`），而不是
`DUPLICATE_OR_REVERSED`。本卡镜像该顺序（测试
`test_resolution_insufficient_beats_duplicate`）。

## 3. 倒退跨 DF 边界时 `label_skip_labels` 为负

`label_skip_labels` 是纯算术
`(to_nominal - from_nominal) - (to_label_index - from_label_index)`。
倒退跨 DF 分钟边界的断言（例如 `00:01:00;02 → 00:00:59;29`）算出 `-2`。
这是 Oracle 的原值，不钳制为 0。下游展示时应注意该字段可为负。

## 4. `NOT_ASSERTED` 的两种含义，本卡只实现其中一种

- 本卡实现的：断言存在，但其标签在当前假设下无法解析
  （DF 跳过标签、59.94 full-frame vendor 标签、非法 rate/mode）→
  `classify_assertions` 输出 `NOT_ASSERTED` finding（Oracle catch 分支形状）。
- 未实现的（属 analyze 层）：整份清单没有任何 `continuity_assertions` 时，
  是否在分析输出里为各段报告 `NOT_ASSERTED`。本卡 `classify_assertions([])`
  返回 `[]`、不产生 finding——“没有断言就不作判断”，不伪造 finding。
  该决定权在 T006（假设枚举）/ T008（analyze 编排）。

## 5. `classify_assertions` 对非法 rate/mode 也输出 `NOT_ASSERTED`

`get_profile_for_mode` 抛出的 `InvalidCombinationError` 是 `FrameShiftError`，
会被 `classify_assertions` 的同一 catch 分支转为 `NOT_ASSERTED`——与 Oracle
`analyzeEditList` 的行为一致。T006 不应依赖这一路径：合法假设应先由枚举
保证合法；严格入口 `classify_continuity` 对非法组合仍直接抛错。

## 6. 未覆盖的范围

- 本卡只做单断言分类，不做多断言一致性检查、不做段间连续性推断、
  不读真实视频、不联网、产品运行时 0 模型调用。
- 59.94 外部一画面帧分辨率扩展不在 MVP 范围内（§4.2）；奇数步长按
  `RESOLUTION_INSUFFICIENT` 处理，不伪装成 1 帧分辨率。
- Windows 实测仍为 `NOT_TESTED`（本 VM 为 Linux；验收命令用 `python3` +
  `PYTHONPATH=src_py`，见 T004 的 `evidence/environment/ADR-T004.md`）。
- `USER_VALUE_NOT_MEASURED` 保留；真人参与者 0。
