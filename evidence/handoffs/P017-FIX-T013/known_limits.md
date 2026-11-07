# P017-FIX-T013 已知限制（known_limits.md）

如实记录，不伪造覆盖、不掩盖缺口。本卡处理 T013 独立审查报告
（`evidence/review/independent-review.md`）的全部 12 项 R-01–R-12：
R-01 修 ADR 清零；R-04、R-06、R-08(a)、R-08(b)、R-10(a) 修好；
其余 P2（R-02、R-03、R-05、R-07、R-09、R-10(b)、R-11、R-12）登记为
非阻断已知项，不改代码。

1. **R-02（缺 hint 键分歧，接受冻结行为）**：declarations 缺
   `interval_convention_hint` 时 Python 报 `INVALID_INPUT /
   INVALID_DECLARATION`，Oracle 报 `NO_VALID_HYPOTHESIS /
   DECLARATION_CONFLICT`。分歧真实存在，但属已登记行为（T008
   `known_limits.md` §1、T008 交接、`analyze.py` 模块 docstring），
   源于 T008 任务卡的明确指令；40 个冻结 fixtures 均无缺键，不受影响。
   不改代码；终审时明示。
2. **R-03（FS-012/013/015 `error_code` 映射，接受冻结行为）**：
   被跳过的 DF 标签，Python 报 `INVALID_INPUT / INVALID_TIMECODE`，
   Oracle 报 `INVALID_INPUT / INVALID_DF_LABEL`；状态、假设排除、witness
   缺失三方一致，仅 code 字符串不同。映射已在 S0 证据
   `evidence/s0/oracle-report.md` §6.6 冻结（`INVALID_DF_LABEL ↔
   InvalidTimecodeError`）。不改代码；可选优化（`analyze()` 层显式映射）
   未做，留待终审决定。
3. **R-05（`first_different_picture_frame` 为 0 时 UI 无警示语，接受现状）**：
   边界相同但源帧不同时 witness 取 `min(in_a, in_b)`，可为 0；0 是两侧共同的
   入点帧，不是“第 0 帧就是错的帧”（T007 `known_limits.md` §2 已警告此误读），
   但 UI 只显示数字 0，无任何说明。本卡未改 UI（任务卡只要求登记）；
   建议终审时在 `WitnessPanel` 或 `witnessSummaryText` 中补一句解释。
4. **R-07（变异测试 36 个断言未真实注入变异，如实记录现状）**：
   `tests/python/test_mutations.py` 的 36 个测试是“若变异存在则该测试失败”的
   精确断言，但从未真的把 core 算法改坏再跑（T012 卡面禁止改 core 算法，
   本卡同样未改）。36/36 通过只能证明区分值被钉住，不能证明测试会在变异下
   变红。本卡未伪造任何注入记录；真实注入-运行-回滚需在复审会话的临时分支
   上做（审查报告建议），不在本卡范围内。
5. **R-09（重复 id 与 witness 层 target 显示名，接受现状）**：
   (a) 两段用同一 `id` 的清单可正常分析，`shortest_witness.segment_id` 与
   UI 的 `segments.find(s => s.id === ...)` 会取到第一段，产生歧义；
   (b) 直接调 `analyze_witness(..., target_timeline_rate="29.97")` 会被接受，
   而经 `analyze()` 同值会被 `TARGET_RATE_REQUIRED` 拒绝。均不影响冻结
   fixtures（id 唯一、target 均为规范 id）。本卡未加唯一性校验、未改
   `_check_target_rate`；留待后续任务决定。
6. **R-10(b)（目标帧率 `<select>` 无空选项，接受现状）**：粘贴的 JSON 若缺
   `target_timeline_rate`，`declarationValue()` 返回 `""`，与任何 option
   都不匹配（显示为空白或首选项），用户可能误以为已选定；所幸是
   fail-closed——提交后服务端返回 `TARGET_RATE_REQUIRED`。本卡只修了
   R-10(a)（Markdown `|` 转义）；(b) 的占位 option 未加，留待后续任务。
   R-10(a) 已修：`io.py` 的 `_escape_md_table_cell` 把 segment id 中的
   `|` 转义为 `\|`，并有测试钉住。
7. **R-11（T006 的 `narrowing_notes` / `legality_reason` 未进 API 输出与 UI，
   接受现状）**：`analyze()` 输出只取 `id/rate/mode/endpoint`，未透传
   `narrowing_notes` 与 `legality_reason`；UI 矩阵只展示 valid/excluded 与
   `/api/rates` 的合法组合。项目书 §8.1 步骤 3 要求的“无效组合原因”现状由
   excluded 的 error_code + `errorCodeExplanation` 覆盖；每条 hint 如何收窄
   候选集与每条合法组合的依据在 API/UI 均不可见。本卡未加字段（会改 API
   输出形状，超出修复卡范围）；留待后续任务或在发布说明中登记。
8. **R-12（Oracle `Rational.toNumber()` 死代码，接受现状）**：`web/oracle/rational.ts:93-95`
   的 `toNumber()` 除定义外无任何调用点；它把精确有理数转成 JS `number`
   （float），虽未进入任何判定路径，但与“禁止 float 作为判定依据”的架构
   不变量（§9.4）并存于同一文件，易被后人误用。本卡未删除（任务卡只要求
   登记）；删除是一行改动，建议复审或 T014 时顺手删除。
9. **R-04 的保留例外（非新分歧，已登记）**：本卡统一的是**大小写**约定，
   Oracle 侧经核查无任何例外（`web/oracle/` 全仓 grep 无 `toUpperCase` /
   `toLowerCase`，`enumerateHypotheses` 全严格全等比较）。但 rate hint 的
   **显示名**归一化（Python `"29.97"` → `"30000/1001"`，Oracle 拒绝）是
   T006 已登记的另一分歧，本卡刻意未动（任务卡限定“只改 Python 侧大小写”，
   且 `analyze.py` docstring 已写明）；`hypothesis_id()` 构造函数的
   `.upper()` 也不在 hint 路径上，未动。
10. **R-06 的保留项**：`__version__` 仍为 `"0.1.0-t001"`（`test_skeleton.py:33`
    断言其前缀，改版本超出文档修复范围）；`THIRD_PARTY_NOTICES.md` 的 151
    是 `package-lock.json` 的 `packages` 对象条目数（含根条目，其中 150 个
    为 `node_modules/` 下具名包），计数方法已写入文件头。
11. **Windows NOT_TESTED**：全部验收在本 Linux 云 VM 上跑出；项目书目标平台
    Windows 11 未实测。T014 发布时须按原计划标注。
12. **USER_VALUE_NOT_MEASURED 保留**：全部证据只证明算法在声明模型内的正确性
    与离线/性能门禁，不证明真实用户价值、采用率或节省时间。
13. **真人参与者 0**：全程无真人访谈、试用、评审或对照实验；E2E 全部自动化。
14. **未做的事**：未改 S0 冻结内核 `rates.py`、`timecode.py`；未改任何冻结
    fixture（`tests/fixtures/FS-*.json`）与 S0 证据；未改 Oracle 的分类/枚举
    语义（R-04 只改 Python 侧；R-08(b) 只加往返校验与测试）；未改规格文件
    `P017_PROJECT_BOOK.md` / `P017_IMPLEMENTATION_PLAN.md` 的字节（R-01 修订
    以 ADR 形式记录）；未用 float 作真值；未读真实视频；未联网；未向
    Drive/GitHub 上传；未对外发消息；未启动终审。
