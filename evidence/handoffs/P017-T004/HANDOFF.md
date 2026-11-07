# P017-T004 交接包 — S1 区间端点语义

> 任务：T004 区间端点语义（CLOSED / HALF_OPEN，59.94 pair 两画面帧端点增量）
> Base commit：`dbeebad`（S0 PASS，`git log` 实测 `dbeebadda1e70e8580c9a38e908f712dee26a57f`）
> 结果 commit：`1b7e007`（工作 commit，见下）/ 最终 HEAD 见末尾说明
> 日期：2026-11-07；施工员：T004（全新会话）；S0 之后第一张卡。

## 完成项

- [x] `src_py/frameshift/intervals.py` 由 5 行空桩替换为完整实现（PROJECT_BOOK §4.5）：
  - `address_units(in, out, endpoint)`：HALF_OPEN `out-in`（要求 `out>in`），CLOSED `out-in+1`（要求 `out>=in`）；零长 HALF_OPEN 与反向区间报 `INVALID_INTERVAL`。
  - `picture_frames(in, out, rate, endpoint)`：地址单位数 × `pictures_per_label`；59.94 pair 的 CLOSED 端点增加一个 frame pair = 两个画面帧。
  - `interval_from_labels(in, out, rate, mode, endpoint)` 与 `interval_from_label_indices(...)`：返回冻结 dataclass `IntervalResult`（标签索引、画面帧索引、地址单位数、画面帧数、精确 `Fraction` 持续时间）；标签解析复用 T002 `timecode.parse_timecode`，DF 跳过标签 / 59.94 full-frame vendor 标签 / 非法 DF 组合原样透传 T002 错误。
  - 全部整数 / `Fraction`；无 float（有源码扫描测试）；端点名归一化（大小写/空白），未知端点报 `INVALID_ENDPOINT`。
- [x] 端点 fixtures：`tests/fixtures/intervals/IV-001…IV-010.json`（新子目录，与冻结的 FS-001…FS-040 分离，见 ADR-T004 ADR-004-3）：
  - IV-001/002：§7.4 规范对，59.94 pair `[100,150)` = 100 画面帧、`[100,150]` = 102 画面帧；
  - IV-003/004：59.94 pair DF 分钟边界 `00:00:59;29 → 00:01:00;02`，HALF_OPEN 2 帧 / CLOSED 4 帧；
  - IV-005/006：29.97 DF 同一边界，HALF_OPEN 1 帧 / CLOSED 2 帧；
  - IV-007：23.976 NDF CLOSED 一小时 = 86,401 画面帧，持续时间 `86487401/24000` 秒；
  - IV-008/009：HALF_OPEN 零长 / CLOSED 反向 → `INVALID_INTERVAL`；
  - IV-010：25 NDF CLOSED 单地址 = 1 画面帧。
  - 每个 fixture 的 `expected` 均先以 `Fraction` 手算核对，再由 Python 测试与 Oracle 交叉核对双重验证。
- [x] 测试：`tests/python/test_intervals.py`（26 个测试方法）+ `tests/python/test_intervals_fixtures.py`（2 个方法，10 个 IV subTest），合计 **28 个新测试**。
- [x] Oracle 一致性：独立 TS BigInt Oracle（T003 冻结，未改动）逐个分析 10 个 IV fixtures，与 `expected` 逐字段比对，**10/10 PASS**（脚本与日志见本包 `oracle-crosscheck.py` / `oracle-crosscheck.log`）。
- [x] S0 回归：`verify-fixtures` 仍为 **40/40**（FS-001…FS-040 未改动），全量 unittest **76/76**（S0 的 48 个测试仍通过）。
- [x] 文档缺口修复（只改文字，不改产品行为）：
  - 新增 `evidence/environment/ADR-T004.md`（`python3` + `PYTHONPATH=src_py` 的原因；README/environment 状态同步；IV fixtures 隔离约定）；
  - `README.md`：状态行由“T001 骨架、无任何算法实现”更新为 S0 PASS + T004 已完成；阶段状态更新；补记 `PYTHONPATH=src_py` 的 CLI 跑法；
  - `evidence/environment/environment.md`：补 §2.2（`PYTHONPATH` 原因）；§9 更新为 T002/T003/T004 已完成。

## 未完成项

- 无。T004 卡片的全部输出与完成定义均已达成。
- 不属本卡：T005 连续性分类、T006 假设枚举、T007 最短漂移见证、T008 规范化与 hash（见“下一任务 T005 的依赖”）。

## 修改文件

```text
M  README.md
M  evidence/environment/environment.md
M  src_py/frameshift/intervals.py
A  evidence/environment/ADR-T004.md
A  evidence/handoffs/P017-T004/            (本交接包)
A  tests/fixtures/intervals/IV-001.json … IV-010.json
A  tests/python/test_intervals.py
A  tests/python/test_intervals_fixtures.py
```

完整清单见 `changed_files.txt`；逐文件 SHA-256 见 `SHA256SUMS.txt`。
未改动：`src_py/frameshift/rates.py`、`timecode.py`（T002）、`web/oracle/**`（T003 Oracle）、`web/src/**`（UI）、`tests/fixtures/FS-*.json`（冻结）、`src_py/frameshift/__main__.py`。

## 验收命令与真实结果

执行目录 `/home/hatch/workspace/p017-frameshift/`；退出码见 `exit_codes.txt`。

| # | 命令 | 退出码 | 真实结果 |
|---|---|---|---|
| 1 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_intervals*.py" -v` | 0 | `Ran 28 tests — OK` |
| 2 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` | 0 | `Ran 76 tests — OK`（含 S0 的 48 个） |
| 3 | `PYTHONPATH=src_py python3 evidence/handoffs/P017-T004/oracle-crosscheck.py` | 0 | `oracle-crosscheck: 10/10 IV fixtures pass` |
| 4 | `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` | 0 | `verify-fixtures: 40/40 fixtures pass` |

关键证据行（任务包要求）：

```text
[100,150) HALF_OPEN 29.97: 50 address units = 50 picture frames
[100,150] CLOSED   29.97: 51 address units = 51 picture frames
[100,150) HALF_OPEN 59.94 pair: 50 address units = 100 picture frames
[100,150] CLOSED   59.94 pair: 51 address units = 102 picture frames
```

（对应测试 `test_half_open_100_150_2997_is_50_frames` 等 4 个 §7.4 规范测试与 IV-001/IV-002。）

## 日志位置

本包内：

- `stdout.log` / `stderr.log`：命令 1 + 命令 2 的完整输出（`-v` 明细在 stderr）。
- `exit_codes.txt`：四个命令的退出码（均为 0）。
- `oracle-crosscheck.log` / `oracle-crosscheck.stderr.log`：命令 3 的输出。
- `verify-fixtures.log` / `verify-fixtures.stderr.log`：命令 4 的输出。
- `oracle-crosscheck.py`：命令 3 的可复跑脚本。
- `test_summary.json`：测试计数汇总。
- `SHA256SUMS.txt`：修改/新增文件的 SHA-256。

## 已知限制

见 `known_limits.md`（要点：本卡只做 §4.5 端点语义，不含累计边界与见证；59.94 奇数帧边界仍由 T002 反向转换负责；IV fixtures 为单段；Windows 实测仍为 `NOT_TESTED`）。

## 失败回退点

- 回退：`git revert <result commit>` 或 `git reset --hard dbeebad`（S0 PASS base commit），即恢复 S0 冻结内核；本卡未创建分支，全部工作在一个 commit 内。
- 回退后 T004 的 `intervals.py` 恢复为 5 行空桩，IV fixtures 与测试一并消失；S0 的 48 个测试与 40/40 fixtures 不受影响（回退前后均已实测）。

## 下一任务 T005 的依赖

- T005（连续性与帧缺失分类）可直接使用本卡冻结的接口：
  - `frameshift.intervals.interval_from_labels(source_in, source_out, rate, mode, endpoint) -> IntervalResult`
  - `frameshift.intervals.interval_from_label_indices(in_label_index, out_label_index, rate, mode, endpoint)`
  - `frameshift.intervals.address_units(...)` / `picture_frames(...)`
  - `frameshift.intervals.InvalidIntervalError`（`.code == "INVALID_INTERVAL"` / `"INVALID_ENDPOINT"`）
  - `IntervalResult` 字段：`rate_id` / `mode` / `endpoint` / `in_label_index` / `out_label_index` / `in_picture_frame_index` / `out_picture_frame_index` / `address_units` / `picture_frames` / `duration_seconds: Fraction`
- T005 不得从任意剪辑 in/out 自动推断连续性（计划书 T005 卡片）；本卡的 DF 分钟边界 fixtures（IV-003…IV-006）可作为其 `LABEL_SKIP_ONLY` 对照输入。
- T005 验收仍用 `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_continuity*.py" -v`。

## 结果 commit 说明

`result_commit.txt` 记录的 hash 是本次提交在填入该文件之前的 commit
（记为 H1）；填入后执行的一次 `git commit --amend`（仅改动交接包内的
hash 记录文件）产生了最终 HEAD（记为 H2，见下行）。两次 commit 的工作树
除 hash 记录文件本身外完全相同；`git log` 中的最终结果 commit 为 H2。

> 最终结果 commit（`git rev-parse HEAD` 实测）：见 `git log --oneline -1`；
> `result_commit.txt` 记录的 `1b7e007` 是填入该文件之前的 commit，
> amend 仅改动了交接包内的 hash 记录文件，工作树其余内容完全相同。
