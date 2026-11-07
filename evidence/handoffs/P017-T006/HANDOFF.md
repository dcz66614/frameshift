# P017-T006 交接包 — S2 合法假设枚举与歧义分析

> 任务：T006 假设枚举（§5.5：UNKNOWN 枚举、非法组合剔除、声明冲突、分隔符提示）
> Base commit：`37db41c`（T005，`git log` 实测 `37db41c4730551743da6df9cd58dc9eed53a3af8`）
> 结果 commit：见 `result_commit.txt`（T006 工作 commit；另见末尾“结果 commit 说明”）
> 日期：2026-11-07；施工员：T006（全新会话）；S2 第一张卡。

## 完成项

- [x] `src_py/frameshift/hypotheses.py` 由 5 行空桩替换为完整实现（PROJECT_BOOK §5.5）：
  - 常量 `AMBIGUOUS` / `UNAMBIGUOUS_WITHIN_MODEL` / `NO_VALID_HYPOTHESIS` /
    `SEPARATOR_STYLE_MISMATCH` / `DECLARATION_CONFLICT` / `UNKNOWN` /
    `MAX_HYPOTHESES = 14`。
  - `Declarations`（`source_rate_hint` / `timecode_mode_hint` /
    `interval_convention_hint` / `target_timeline_rate=None`）+
    `from_dict()`：三 hint 键必填；大小写不敏感规范化；速率提示经 T002
    `get_profile` 规范化（显示名 `"29.97"` → `"30000/1001"`）；未知提示值
    原样保留以走 `DECLARATION_CONFLICT` 路径；结构畸形报
    `InvalidDeclarationError`（code `INVALID_DECLARATION`）。
  - `Hypothesis` 冻结 dataclass：`id`（`"<rate>|<mode>|<endpoint>"`）、`rate`、
    `mode`、`endpoint`、精确 `profile`（T002 `RateProfile`）、
    `legality_reason`、`separator_mismatch`；`to_dict()` 为 Oracle 兼容
    4 键（id/rate/mode/endpoint，同键序）；`to_detail_dict()` 另附
    display_name、精确 picture_rate、nominal_label_rate、
    pictures_per_label、drop_count、合法性原因与分隔符标志。**无 score /
    rank / probability 字段**（无概率排序、无 LLM、无默认最可能选择；
    有显式测试锁定）。
  - `ExcludedCombination`：每个被剔除的非法 rate/mode 组合 + T002 冻结的
    标准依据原因（SMPTE ST 12-1 §7.2 / §6.2），不静默改写为 NDF。
  - `enumerate_hypotheses(declarations, segments=None)`：UNKNOWN 字段枚举；
    合法性以 T002 `legal_combinations` / `get_profile_for_mode` 为准；
    全未知恰好 14 假设（7 合法 rate/mode × 2 端点），按 hypothesis id
    字典序排列（与 Oracle 同序）；非法组合剔除并说明原因；显式非法声明
    → 0 假设 + `NO_VALID_HYPOTHESIS` / `DECLARATION_CONFLICT`；结果带
    `narrowing_notes`（逐维说明每个 hint 如何收窄候选：几选几、排除几组、
    最终枚举数）。
  - `candidate_status(n)`：0 → `NO_VALID_HYPOTHESIS`，1 →
    `UNAMBIGUOUS_WITHIN_MODEL`，≥2 → `AMBIGUOUS`（候选数量状态；最终
    §7.5 状态还需 T007 的结果比较，见已知限制 §1）。
  - `separator_hint(label)` / 分隔符规则：`;` 为 DF 标记，`:` 中性永不警告；
    仅当声明显式 NDF 且 segment 标签含 `;` 时顶层 warnings 含
    `SEPARATOR_STYLE_MISMATCH`（声明胜出，与 Oracle `analyzeEditList`
    规则逐字一致）；UNKNOWN mode 下无顶层警告，但各 NDF 候选仍逐个标记
    `separator_mismatch=True`。
  - 全部整数 / 精确 profile；无 float 作真值（有源码扫描测试）；
    不读真实视频、不联网、产品运行时 0 模型调用。
- [x] 测试：`tests/python/test_hypotheses.py`（51 个测试方法）+
  `tests/python/test_hypotheses_fixtures.py`（2 个方法，FS-017/018/019/
  025/026/027/038 共 7 个 subTest），合计 **53 个新测试**，全部通过。
  - 全未知 = 14 假设，id 列表与 Oracle 逐字相同；恰好排除 3 组非法组合
    （24+DF、23.976+DF、25+DF），原因含 SMPTE ST 12-1。
  - FS-025（rate+mode 未知）= 7、FS-026（mode 未知）= 2、FS-027（endpoint
    未知）= 2，状态均为 `AMBIGUOUS`；FS-038 = 1 + `SEPARATOR_STYLE_MISMATCH`
    警告，状态 `UNAMBIGUOUS_WITHIN_MODEL`；FS-017/018/019 = 0 +
    `NO_VALID_HYPOTHESIS` / `DECLARATION_CONFLICT`，非法组合未被改写为 NDF。
  - 未知提示值（`"30/1"` / `"XX"` / `"BOTH"`）→ 冲突，不抛异常；结构畸形
    → `InvalidDeclarationError`。
  - 枚举确定性：两次调用结果相等；`to_dict()` 为 Oracle 形状；59.94
    pair 候选 `pictures_per_label == 2`。
- [x] FS-017/018/019/025/026/027/038 逐项 Oracle 对照：独立 live 对照脚本
  `oracle-crosscheck.py`（构建冻结 T003 Oracle → `node cli.js --all` →
  Python 重算 → 三方比对），**7/7 PASS（python == oracle == frozen
  expected）**，见下表与 `oracle-crosscheck.log`。
- [x] 全量回归：`PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` →
  **175/175**（T005 完成后的 122 个仍通过 + 本卡 53 个）。
- [x] S0 回归：`verify-fixtures` 仍为 **40/40**（FS-001…FS-040 未改动）。

## 未完成项

- 无。T006 卡片的全部输出与完成定义均已达成（每个候选都带 profile、mode、
  endpoint、语法提示冲突和合法性原因；全未知最多 14 假设；显式提示收窄
  候选；冲突返回 `NO_VALID_HYPOTHESIS`；歧义返回 `AMBIGUOUS`）。
- 不属本卡：T007 最短漂移见证、T008 规范化与 hash（见“下一任务 T007 的依赖”）。
- 假设 fixtures：本卡未新增 / 未修改 `tests/fixtures/FS-*.json`（T003 已冻结，
  只能由新修复任务更新）；“假设 fixtures”由 `test_hypotheses_fixtures.py`
  以冻结 FS-017/018/019/025/026/027/038 为输入驱动覆盖，另加
  `test_hypotheses.py` 内的内联声明用例。

## 修改文件

```text
M  src_py/frameshift/hypotheses.py
A  tests/python/test_hypotheses.py
A  tests/python/test_hypotheses_fixtures.py
A  evidence/handoffs/P017-T006/            (本交接包)
```

完整清单见 `changed_files.txt`；逐文件 SHA-256 见 `SHA256SUMS.txt`。
未改动：`src_py/frameshift/rates.py`、`timecode.py`（T002）、`intervals.py`
（T004）、`continuity.py`（T005）、`web/oracle/**`（T003 Oracle）、
`web/src/**`（UI）、`tests/fixtures/FS-*.json`（冻结）。

## 验收命令与真实结果

执行目录 `/home/hatch/workspace/p017-frameshift/`；退出码见 `exit_codes.txt`。

| # | 命令 | 退出码 | 真实结果 |
|---|---|---|---|
| 1 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_hypotheses*.py" -v` | 0 | `Ran 53 tests — OK` |
| 2 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` | 0 | `Ran 175 tests — OK`（含 T005 完成后的 122 个） |
| 3 | `PYTHONPATH=src_py python3 evidence/handoffs/P017-T006/oracle-crosscheck.py` | 0 | `oracle-crosscheck: 7/7 hypothesis fixtures pass` |
| 4 | `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` | 0 | `verify-fixtures: 40/40 fixtures pass` |

关键证据行（命令 3）：

```text
FS-017: PASS status=NO_VALID_HYPOTHESIS count=0 ids=[] warnings=[] error=DECLARATION_CONFLICT
FS-018: PASS status=NO_VALID_HYPOTHESIS count=0 ids=[] warnings=[] error=DECLARATION_CONFLICT
FS-019: PASS status=NO_VALID_HYPOTHESIS count=0 ids=[] warnings=[] error=DECLARATION_CONFLICT
FS-025: PASS status=AMBIGUOUS count=7 ids=['24/1|NDF|HALF_OPEN', '24000/1001|NDF|HALF_OPEN', '25/1|NDF|HALF_OPEN', '30000/1001|DF|HALF_OPEN', '30000/1001|NDF|HALF_OPEN', '60000/1001|DF|HALF_OPEN', '60000/1001|NDF|HALF_OPEN'] warnings=[] error=None
FS-026: PASS status=AMBIGUOUS count=2 ids=['30000/1001|DF|HALF_OPEN', '30000/1001|NDF|HALF_OPEN'] warnings=[] error=None
FS-027: PASS status=AMBIGUOUS count=2 ids=['30000/1001|NDF|CLOSED', '30000/1001|NDF|HALF_OPEN'] warnings=[] error=None
FS-038: PASS status=UNAMBIGUOUS_WITHIN_MODEL count=1 ids=['30000/1001|NDF|HALF_OPEN'] warnings=['SEPARATOR_STYLE_MISMATCH'] error=None
```

## FS-017/018/019/025/026/027/038 与 Oracle 的逐项对照结果

对照方法：不读 fixture 的 `expected` 分类字段作输入——Python 只读各
fixture 的 `declarations` 与 `segments`，用 `enumerate_hypotheses` 独立
重算，再与**实时运行的 Oracle 输出**和冻结期望三方逐字段比对（脚本
`oracle-crosscheck.py`）。三方在 7/7 用例上完全一致（状态、假设数、
假设 id 顺序、warnings、error_code）：

| Fixture | 声明 | Python | Oracle | 冻结期望 | 三方 |
|---|---|---|---|---|---|
| FS-017 | 23.976 + DF | 0 / NO_VALID_HYPOTHESIS / DECLARATION_CONFLICT | 同左 | 同左 | PASS |
| FS-018 | 24 + DF | 0 / NO_VALID_HYPOTHESIS / DECLARATION_CONFLICT | 同左 | 同左 | PASS |
| FS-019 | 25 + DF | 0 / NO_VALID_HYPOTHESIS / DECLARATION_CONFLICT | 同左 | 同左 | PASS |
| FS-025 | rate+mode UNKNOWN, HALF_OPEN | 7 / AMBIGUOUS | 同左 | 同左 | PASS |
| FS-026 | mode UNKNOWN @29.97 | 2 / AMBIGUOUS | 同左 | 同左 | PASS |
| FS-027 | endpoint UNKNOWN @29.97 NDF | 2 / AMBIGUOUS | 同左 | 同左 | PASS |
| FS-038 | NDF + `;` 标签 | 1 / UNAMBIGUOUS_WITHIN_MODEL / SEPARATOR_STYLE_MISMATCH | 同左 | 同左 | PASS |

另：`test_hypotheses_fixtures.py` 用 Python 核心重算 7 个 fixture 的枚举，
与冻结期望逐字段相等（7 个 subTest）；`oracle-crosscheck.log` 为 live
Oracle 三方比对的原始输出。

## 日志位置

本包内：

- `stdout.log` / `stderr.log`：命令 1 + 命令 2 的完整输出（unittest `-v`
  明细写在 stderr，stdout 为空——这是 unittest 的真实行为，不是日志缺失）。
- `exit_codes.txt`：四个命令的退出码（均为 0）。
- `oracle-crosscheck.log` / `oracle-crosscheck.stderr.log`：命令 3 的输出。
- `verify-fixtures.log` / `verify-fixtures.stderr.log`：命令 4 的输出。
- `oracle-crosscheck.py`：命令 3 的可复跑脚本。
- `test_summary.json`：测试计数汇总。
- `SHA256SUMS.txt`：实现 / 测试 / 对照脚本文件的 SHA-256（`result_commit.txt`
  除外，见下）。

## 已知限制

见 `known_limits.md`（要点：`EnumerationResult.status` 是候选数量状态，
最终 §7.5 状态还需 T007 的结果比较；显示名速率提示的规范化与 Oracle 严格
行为有差异；分隔符提示只扫描 segments；逐候选 `separator_mismatch` 比顶层
warnings 更宽；未知提示值按冲突处理；T005 登记的 `0 < actual < expected`
边缘语义张力未动；Windows 实测仍为 `NOT_TESTED`）。

## 失败回退点

- 回退：`git revert <result commit>` 或 `git reset --hard 37db41c`（T005
  base commit），即恢复 T005 冻结状态；本卡未创建分支，工作在一个 commit
  内（另加一个仅记录 hash 的打包 commit，见下）。
- 回退后 `hypotheses.py` 恢复为 5 行空桩，测试与交接包一并消失；T005 的
  122 个测试与 40/40 fixtures 不受影响（回退点即 base commit 的实测状态）。
- 不得删掉 UNKNOWN 行为：本卡的回退即整体回到 T005 状态，UNKNOWN 枚举随
  空桩一并消失是回退点的定义行为，不是部分删除；任何部分修复都不得把
  UNKNOWN 改写为默认最可能值。

## 下一任务 T007 的依赖

- T007（最短漂移见证）可直接使用本卡冻结的接口：
  - `frameshift.hypotheses.enumerate_hypotheses(declarations, segments=None)
    -> EnumerationResult`（declarations 为 dict 或 `Declarations`；
    segments 为 segment dict 列表，仅读 `source_in` / `source_out` 作分隔符
    提示，不计算帧）
  - `frameshift.hypotheses.EnumerationResult`：`.hypotheses`（按 id 字典序
    的 `Hypothesis` 元组）、`.hypothesis_ids`、`.count`（≤14）、
    `.excluded_combinations`（`ExcludedCombination`：rate/mode/reason）、
    `.warnings`（`SEPARATOR_STYLE_MISMATCH` 或空）、`.narrowing_notes`、
    `.status`（候选数量状态）、`.error_code`（无假设时
    `DECLARATION_CONFLICT`，否则 None）、`.to_dict()`（假设矩阵摘要）
  - `frameshift.hypotheses.Hypothesis`：`.id`（`"<rate>|<mode>|<endpoint>"`）、
    `.rate`（标准 rate id）、`.mode`、`.endpoint`、`.profile`
    （T002 `RateProfile`：`picture_rate` Fraction、
    `pictures_per_label`、nominal_label_rate、drop_count）、
    `.legality_reason`、`.separator_mismatch`；`.to_dict()` 为 Oracle 兼容
    4 键，`.to_detail_dict()` 为矩阵详情；无 score/rank/probability
  - `frameshift.hypotheses.hypothesis_id(rate, mode, endpoint)`（rate 可用
    显示名，规范化为标准 id）
  - `frameshift.hypotheses.Declarations.from_dict(doc)`（三 hint 键必填；
    未知提示值保留原文走冲突路径；结构畸形报 `InvalidDeclarationError`，
    code `INVALID_DECLARATION`）
  - `frameshift.hypotheses.candidate_status(count)`（0 → NO_VALID_HYPOTHESIS；
    1 → UNAMBIGUOUS_WITHIN_MODEL；≥2 → AMBIGUOUS，候选数量状态）
  - `frameshift.hypotheses.separator_hint(label)`（`";"` → `"DF"`；
    `":"` → `"NDF"`；无可识别尾部 → None）
  - 常量：`AMBIGUOUS` / `UNAMBIGUOUS_WITHIN_MODEL` /
    `NO_VALID_HYPOTHESIS` / `SEPARATOR_STYLE_MISMATCH` /
    `DECLARATION_CONFLICT` / `UNKNOWN` / `MAX_HYPOTHESES == 14`
  - `frameshift.hypotheses.InvalidDeclarationError`（`.code ==
    "INVALID_DECLARATION"`，仅用于结构畸形的声明；未知提示值不是它）
- T007 注意：
  - **不要用 `EnumerationResult.status == AMBIGUOUS` 直接当作最终分析状态。**
    §7.5 要求比较各候选的计算结果是否不同：多候选仍可能结果一致（例如
    DF vs NDF 标签从未跨过 drop 边界），此时最终状态是
    `UNAMBIGUOUS_WITHIN_MODEL`。T007 比较 `interval_from_labels` 在各假设
    下的源帧位置与累计目标帧坐标（T004 接口）后才能定最终状态；本卡的
    status 只是候选数量层面的状态。
  - 候选的帧计算应复用 T004 `interval_from_labels(source_in, source_out,
    rate, mode, endpoint)`（每假设一个 `IntervalResult`：画面帧数、
    精确秒数 `duration_seconds`）；目标帧坐标复用 T002
    `target_frame_coordinate`（Fraction，OFF_GRID 不舍入）。
  - 连续性断言按 T005 `classify_assertions(assertions, hypothesis_id,
    rate, mode)` 逐假设分类；注意 T005 交接的提醒：非法 rate/mode 下它也
    会转 `NOT_ASSERTED`，但本卡枚举已保证所有候选合法，T007 不应把非法
    组合喂给它。
  - 本卡未引入任何排序偏好：witness 的假设对选择须按项目书 §5.6（最短
    前缀 → hypothesis_id 字典序 → 最早不同边界），不得挑“最可能”假设。
- T007 验收仍用 `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_witness*.py" -v`。

## 结果 commit 说明

一个文件无法包含其自身所在 commit 的 hash（hash 定点问题：commit hash 由包含该文件的 tree 决定），因此本卡不用 `amend`（T004 的做法会使 `result_commit.txt` 变成 amend 前的旧 hash）。实际做法是两个 commit，不做任何 amend：

1. **T006 工作 commit**（消息即任务要求的格式，含真实测试数）：包含 `hypotheses.py`、两个测试文件与除 `result_commit.txt` 外的全部交接包文件。其 hash 即 `result_commit.txt` 所填之值，也是本 HANDOFF 所述“结果 commit”。
2. **打包 commit**（仅新增 `result_commit.txt`，消息 `T006: record result commit hash`）：最终 HEAD；除该文件外不改任何内容。

`result_commit.txt` 因此命名的是包含全部 T006 实现与证据的工作 commit（在 `git log` 中可见，是最终 HEAD 的父 commit），而非一个被 amend 替换掉的旧 hash。两个 hash 均记录在 `result_commit.txt` 的注释行与本节，`git log --oneline -3` 可核对。
