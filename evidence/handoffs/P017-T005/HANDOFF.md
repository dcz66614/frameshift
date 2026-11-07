# P017-T005 交接包 — S1 连续性与帧缺失分类

> 任务：T005 连续性分类（LABEL_SKIP_ONLY vs ACTUAL_FRAME_GAP，§5.7）
> Base commit：`bf2308c`（T004，`git log` 实测 `bf2308ca0a1aa5e3447d3860a942562306bf9168`）
> 结果 commit：见 `result_commit.txt`（T005 工作 commit；另见末尾“结果 commit 说明”）
> 日期：2026-11-07；施工员：T005（全新会话）；S1 第二张卡。

## 完成项

- [x] `src_py/frameshift/continuity.py` 由 5 行空桩替换为完整实现（PROJECT_BOOK §5.7）：
  - 六个状态常量 `CONTIGUOUS` / `LABEL_SKIP_ONLY` / `ACTUAL_FRAME_GAP` / `DUPLICATE_OR_REVERSED` / `RESOLUTION_INSUFFICIENT` / `NOT_ASSERTED`。
  - `ContinuityFinding` 冻结 dataclass，字段与 Oracle `ContinuityFinding` 接口逐字段对应（`id` / `hypothesis_id` / `classification` / `actual_picture_frame_step` / `expected_picture_frame_step` / `missing_picture_frames` / `label_skip_labels`），`to_dict()` 按 Oracle 键序序列化。
  - `ContinuityAssertion`（`id` / `from_timecode` / `to_timecode` / `expected_picture_frame_step`）+ `from_dict()` 校验（缺键、非字符串标签、非整数步长报 `INVALID_CONTINUITY_ASSERTION`）。
  - `label_skip_labels(from, to)`：`(to_nominal - from_nominal) - (to_label_index - from_label_index)`，与 Oracle 公式逐字相同（NDF 为 0；29.97 / 59.94 pair DF 分钟边界为 2；十分钟边界为 0；倒退跨 DF 边界为 -2，不钳制）。
  - `classify_step(actual, expected, skipped_labels, rate)`：纯整数判定树，按 Oracle 判定顺序——(1) 59.94 pair 且预期步长为奇数 → `RESOLUTION_INSUFFICIENT`（`missing=None`）；(2) `actual <= 0` → `DUPLICATE_OR_REVERSED`（`missing = actual - expected`）；(3) `actual == expected` 且 `skip > 0` → `LABEL_SKIP_ONLY`，`skip == 0` → `CONTIGUOUS`（`missing = 0`）；(4) 其余正步长 → `ACTUAL_FRAME_GAP`（`missing = actual - expected`）。
  - `classify_continuity(...)`：严格入口，标签解析复用 T002 `parse_timecode`，DF 跳过标签 / 59.94 full-frame vendor 标签 / 非法 rate/mode 组合原样透传 T002 / rates 错误，不猜测、不重解析。
  - `classify_assertion(...)`（单个断言，dict 或对象）与 `classify_assertions(...)`（列表，保持输入顺序）：后者镜像 Oracle `analyzeEditList` 的 continuity 循环——断言标签在该假设下无法解析时输出 `NOT_ASSERTED` finding（actual 0 / missing null / label_skip 0），而不是中断列表；无断言时返回 `[]`，不作任何推断。
  - `not_asserted_finding(...)`：Oracle catch 分支形状的 `NOT_ASSERTED` finding 构造器。
  - 全部整数；无 float（有源码扫描测试）；`hypothesis_id` 原样透传（通常形如 `"<rate>|<mode>|<endpoint>"`，端点不参与分类）。
- [x] 测试：`tests/python/test_continuity.py`（44 个测试方法）+ `tests/python/test_continuity_fixtures.py`（2 个方法，FS-030–036 共 7 个 subTest），合计 **46 个新测试**，全部通过。
  - §5.7  worked examples：29.97 DF `59;29 → 1;02` 为 `LABEL_SKIP_ONLY`（actual 1 / missing 0 / skip 2），`59;29 → 1;03` 为 `ACTUAL_FRAME_GAP`（actual 2 / missing 1）；59.94 pair 对应为 actual 2 / actual 4（missing 2）。
  - 十分钟边界 `00:09:59;29 → 00:10:00;00` 为 `CONTIGUOUS`（skip 0），不是 label skip。
  - 59.94 奇数步长优先于重复判定（`RESOLUTION_INSUFFICIENT` 胜过 `DUPLICATE_OR_REVERSED`）；倒退跨 DF 边界 `label_skip_labels = -2`。
  - `0 < actual < expected` 按 Oracle 落入 `ACTUAL_FRAME_GAP` 且 `missing` 为负（见已知限制）。
  - 未声明（`[]` → `[]`）、不可解析断言 → `NOT_ASSERTED`、畸形断言报 `INVALID_CONTINUITY_ASSERTION`（不是 `NOT_ASSERTED`）。
  - T004 合同集成：`interval_from_labels` 的 in/out 画面帧索引差作为 `actual` 步长输入 `classify_step`。
  - 无“从 segment in/out 推断连续性”的入口（断言不存在相关函数名）。
- [x] FS-030–036 逐项 Oracle 对照：独立 live 对照脚本 `oracle-crosscheck.py`（构建冻结 T003 Oracle → `node cli.js --all` → Python 重算 → 三方比对），**7/7 PASS（python == oracle == frozen expected）**，见下表与 `oracle-crosscheck.log`。
- [x] 全量回归：`PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` → **122/122**（T004 完成后的 76 个仍通过 + 本卡 46 个）。
- [x] S0 回归：`verify-fixtures` 仍为 **40/40**（FS-001…FS-040 未改动）。

## 未完成项

- 无。T005 卡片的全部输出与完成定义均已达成（正常 DF 标签跳跃不被判为真实帧丢失；见 FS-031 / FS-033）。
- 不属本卡：T006 假设枚举、T007 最短漂移见证、T008 规范化与 hash（见“下一任务 T006 的依赖”）。

## 修改文件

```text
M  src_py/frameshift/continuity.py
A  tests/python/test_continuity.py
A  tests/python/test_continuity_fixtures.py
A  evidence/handoffs/P017-T005/            (本交接包)
```

完整清单见 `changed_files.txt`；逐文件 SHA-256 见 `SHA256SUMS.txt`。
未改动：`src_py/frameshift/rates.py`、`timecode.py`（T002）、`intervals.py`（T004）、`web/oracle/**`（T003 Oracle）、`web/src/**`（UI）、`tests/fixtures/FS-*.json`（冻结）、`src_py/frameshift/__main__.py`（未扩展 verify-fixtures，本卡不改它——Python 侧 continuity 对照由本包 `oracle-crosscheck.py` 与 `test_continuity_fixtures.py` 覆盖）。

## 验收命令与真实结果

执行目录 `/home/hatch/workspace/p017-frameshift/`；退出码见 `exit_codes.txt`。

| # | 命令 | 退出码 | 真实结果 |
|---|---|---|---|
| 1 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_continuity*.py" -v` | 0 | `Ran 46 tests — OK` |
| 2 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` | 0 | `Ran 122 tests — OK`（含 T004 完成后的 76 个） |
| 3 | `PYTHONPATH=src_py python3 evidence/handoffs/P017-T005/oracle-crosscheck.py` | 0 | `oracle-crosscheck: 7/7 continuity fixtures pass` |
| 4 | `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` | 0 | `verify-fixtures: 40/40 fixtures pass` |

关键证据行（命令 1 + 命令 3）：

```text
29.97 DF 00:00:59;29 -> 00:01:00;02, expected 1: LABEL_SKIP_ONLY, actual 1, missing 0, label_skip 2
29.97 DF 00:00:59;29 -> 00:01:00;03, expected 1: ACTUAL_FRAME_GAP, actual 2, missing 1, label_skip 2
59.94 pair DF 00:00:59;29 -> 00:01:00;02, expected 2: LABEL_SKIP_ONLY, actual 2, missing 0, label_skip 2
59.94 pair DF 00:00:59;29 -> 00:01:00;03, expected 2: ACTUAL_FRAME_GAP, actual 4, missing 2, label_skip 2
```

（对应 FS-031–FS-034；完整 7 行见 `oracle-crosscheck.log`。）

## FS-030–036 与 Oracle 的逐项对照结果

对照方法：不读 fixture 的 `expected.continuity_findings` 分类字段作输入——Python 只读各 fixture 的 `continuity_assertions` 字段与 declarations 的 rate/mode，用 `classify_assertions` 独立重算，再与 **实时运行的 Oracle 输出** 和冻结期望三方逐字段比对（脚本 `oracle-crosscheck.py`）。三方在 7/7 用例上完全一致：

| Fixture | 断言（from → to，预期步长） | Python 分类 | Oracle 分类 | 冻结期望 | 三方 |
|---|---|---|---|---|---|
| FS-030 | 59.94 NDF `00:00:00:00 → 00:00:00:01`，预期 1 | `RESOLUTION_INSUFFICIENT`（actual 2，missing null，skip 0） | 同左 | 同左 | PASS |
| FS-031 | 29.97 DF `00:00:59;29 → 00:01:00;02`，预期 1 | `LABEL_SKIP_ONLY`（actual 1，missing 0，skip 2） | 同左 | 同左 | PASS |
| FS-032 | 29.97 DF `00:00:59;29 → 00:01:00;03`，预期 1 | `ACTUAL_FRAME_GAP`（actual 2，missing 1，skip 2） | 同左 | 同左 | PASS |
| FS-033 | 59.94 pair DF `00:00:59;29 → 00:01:00;02`，预期 2 | `LABEL_SKIP_ONLY`（actual 2，missing 0，skip 2） | 同左 | 同左 | PASS |
| FS-034 | 59.94 pair DF `00:00:59;29 → 00:01:00;03`，预期 2 | `ACTUAL_FRAME_GAP`（actual 4，missing 2，skip 2） | 同左 | 同左 | PASS |
| FS-035 | 29.97 NDF `00:00:00:10 → 00:00:00:11`，预期 1 | `CONTIGUOUS`（actual 1，missing 0，skip 0） | 同左 | 同左 | PASS |
| FS-036 | 29.97 NDF `00:00:00:11 → 00:00:00:10`，预期 1 | `DUPLICATE_OR_REVERSED`（actual -1，missing -2，skip 0） | 同左 | 同左 | PASS |

另：`test_continuity_fixtures.py` 用 Python 核心重算 7 个 fixture 的 finding dict，与冻结期望逐字段相等（7 个 subTest）；`oracle-crosscheck.log` 为 live Oracle 三方比对的原始输出。

## 日志位置

本包内：

- `stdout.log` / `stderr.log`：命令 1 + 命令 2 的完整输出（unittest `-v` 明细写在 stderr，stdout 为空——这是 unittest 的真实行为，不是日志缺失）。
- `exit_codes.txt`：四个命令的退出码（均为 0）。
- `oracle-crosscheck.log` / `oracle-crosscheck.stderr.log`：命令 3 的输出。
- `verify-fixtures.log` / `verify-fixtures.stderr.log`：命令 4 的输出。
- `oracle-crosscheck.py`：命令 3 的可复跑脚本。
- `test_summary.json`：测试计数汇总。
- `SHA256SUMS.txt`：实现 / 测试 / 对照脚本文件的 SHA-256（`result_commit.txt` 除外，见下）。

## 已知限制

见 `known_limits.md`（要点：`0 < actual < expected` 按 Oracle 落入 `ACTUAL_FRAME_GAP` 且 `missing` 为负，与项目书 §5.7 字面“大于”表述存在张力，以 Oracle 冻结行为为准；`RESOLUTION_INSUFFICIENT` 优先于 `DUPLICATE_OR_REVERSED`；倒退跨 DF 边界的 `label_skip_labels` 为负；`NOT_ASSERTED` 只覆盖“断言标签在该假设下无法解析”，无断言时不产生 finding，是否在分析输出里为无断言段报告 `NOT_ASSERTED` 由 T006/T008 的 analyze 层决定；Windows 实测仍为 `NOT_TESTED`）。

## 失败回退点

- 回退：`git revert <result commit>` 或 `git reset --hard bf2308c`（T004 base commit），即恢复 T004 冻结状态；本卡未创建分支，工作在一个 commit 内（另加一个仅记录 hash 的打包 commit，见下）。
- 回退后 `continuity.py` 恢复为 5 行空桩，测试与交接包一并消失；T004 的 76 个测试与 40/40 fixtures 不受影响（回退点即 base commit 的实测状态）。
- 若不能可靠区分则收窄为 `NOT_ASSERTED`、不猜测：本卡已实现该收窄路径——`classify_assertions` 对任何无法解析的断言输出 `NOT_ASSERTED`；但本卡的 7 个 FS 用例与 46 个测试全部通过，未触发收窄。

## 下一任务 T006 的依赖

- T006（假设枚举）可直接使用本卡冻结的接口：
  - `frameshift.continuity.classify_continuity(assertion_id, hypothesis_id, from_timecode, to_timecode, expected_picture_frame_step, rate, mode) -> ContinuityFinding`（严格：标签解析失败时抛 T002 / rates 错误）
  - `frameshift.continuity.classify_assertion(assertion, hypothesis_id, rate, mode)`（单个断言，dict 或 `ContinuityAssertion`）
  - `frameshift.continuity.classify_assertions(assertions, hypothesis_id, rate, mode) -> list[ContinuityFinding]`（镜像 Oracle `analyzeEditList` 的 continuity 循环：每断言一个 finding、保持输入顺序、不可解析 → `NOT_ASSERTED`、无断言 → `[]`；畸形断言对象仍抛 `InvalidContinuityError`）
  - `frameshift.continuity.classify_step(actual, expected, skipped_labels, rate) -> (classification, missing)`（纯整数判定树；T004 `IntervalResult` 的 `out_picture_frame_index - in_picture_frame_index` 可直接作 `actual`）
  - `frameshift.continuity.label_skip_labels(from_parsed, to_parsed)`（Oracle 公式）
  - `frameshift.continuity.not_asserted_finding(assertion_id, hypothesis_id, expected_step)`（Oracle catch 分支形状）
  - `frameshift.continuity.ContinuityFinding.to_dict()`（Oracle 兼容 dict，可直接放入 `frameshift.analysis/v1` 的 `continuity_findings`）
  - `frameshift.continuity.InvalidContinuityError`（`.code == "INVALID_CONTINUITY_ASSERTION"`，仅用于畸形断言对象；标签解析失败仍是 T002 的 `InvalidTimecodeError` / `Unsupported59_94FullFrameProfileError` / rates 的 `InvalidCombinationError`）
  - 状态常量：`CONTIGUOUS` / `LABEL_SKIP_ONLY` / `ACTUAL_FRAME_GAP` / `DUPLICATE_OR_REVERSED` / `RESOLUTION_INSUFFICIENT` / `NOT_ASSERTED`，及 `CONTINUITY_STATUSES`。
- T006 注意：`classify_assertions` 在 rate/mode 非法时也会把每个断言转为 `NOT_ASSERTED`（因为 `get_profile_for_mode` 抛 `FrameShiftError`，被同一 catch 分支捕获——与 Oracle `analyzeEditList` 的行为一致）；T006 不应依赖这一路径，合法假设应先由枚举保证合法。
- T006 验收仍用 `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_hypotheses*.py" -v`。

## 结果 commit 说明

一个文件无法包含其自身所在 commit 的 hash（hash 定点问题：commit hash 由包含该文件的 tree 决定），因此本卡不用 `amend`（T004 的做法会使 `result_commit.txt` 变成 amend 前的旧 hash）。实际做法是两个 commit，不做任何 amend：

1. **T005 工作 commit**（消息即任务要求的格式，含真实测试数）：包含 `continuity.py`、两个测试文件与除 `result_commit.txt` 外的全部交接包文件。其 hash 即 `result_commit.txt` 所填之值，也是本 HANDOFF 所述“结果 commit”。
2. **打包 commit**（仅新增 `result_commit.txt`，消息 `T005: record result commit hash`）：最终 HEAD；除该文件外不改任何内容。

`result_commit.txt` 因此命名的是包含全部 T005 实现与证据的工作 commit（在 `git log` 中可见，是最终 HEAD 的父 commit），而非一个被 amend 替换掉的旧 hash。两个 hash 均记录在 `result_commit.txt` 的注释行与本节，`git log --oneline -3` 可核对。
