# P017-T008 交接包 — S2 规范化输出与 SHA-256

> 任务：T008 规范化输出与 SHA-256（§7.1：规范化 JSON、分数字符串、稳定排序、运行 hash；§8.2 确定性与 hash）
> Base commit：`d6aaf33`（T007，`git log` 实测 `d6aaf33bd59e3c89fb2bfb2b096b1d7299943953`）
> 结果 commit：见 `result_commit.txt`（T008 工作 commit；另见末尾“结果 commit 说明”）
> 日期：2026-11-07；施工员：T008（全新会话）；S2 第三张卡。

## 完成项

- [x] `src_py/frameshift/canonical.py` 由 5 行空桩替换为完整实现（PROJECT_BOOK §7.1 / §8.2）：
  - 常量 `CANONICAL_VERSION = "frameshift.canonical/v1"`（规范化 + hash 规则的版本，写进 hash 文档，规则变则版本变）、`ANALYSIS_SCHEMA = "frameshift.analysis/v1"`、`EDIT_LIST_SCHEMA = "frameshift.edit-list/v1"`、`USER_VALUE_STATUS = "USER_VALUE_NOT_MEASURED"`。
  - `fraction_str(Fraction)`：规范化 `"numerator/denominator"`（整数也带 `/1`），与 `witness.fraction_str` 同规则；canonical 层把 T002–T007 `to_dict()` 产出的 `"n/d"` 字符串当作不透明字符串，绝不反解析回 Fraction。
  - `canonicalize(value)`：`None` / `bool` / `int` / `str` 直通；`Fraction` → `"n/d"` 字符串；`list` / `tuple` → 保序 list；`dict` 值递归规范化、键必须是字符串；`float` 一律拒绝（`CanonicalError`，code `NON_CANONICAL_VALUE`）；`set` / `object` / `bytes` 等一律拒绝。结果只含 JSON 安全类型，且幂等。
  - `canonical_json(value)`：`sort_keys=True`、无空白分隔符、`ensure_ascii=False`（中文标签保持 UTF-8 原文，不转 `\uXXXX`）；`canonical_bytes(value)` 为待 hash 的 UTF-8 字节；`sha256_hex(bytes)` 为 64 位小写 hex。
  - `compute_run_hash(canonical_input, canonical_result)`：hash 文档恰为 `{"algorithm_version": CANONICAL_VERSION, "input": ..., "result": ...}`，返回 `"sha256:<hex>"`。只覆盖规范化输入、算法版本、规范化结果（不含 `run_hash` 自身）；不含 wall-clock 时间、随机 runId、UI 状态。
  - `CanonicalError` 刻意**不**继承 `FrameShiftError`：序列化失败不是分析输入失败，绝不能被 analyze 层的 `INVALID_INPUT` 映射误捕（见 `known_limits.md` §8）。
- [x] `src_py/frameshift/analyze.py` 由 5 行空桩替换为完整实现：`frameshift.analysis/v1` 的完整分析入口 `analyze(doc)`，把 T006 枚举 + T007 witness + T005 连续性 + T008 规范化串成一次调用：
  - 检查顺序与冻结 TypeScript BigInt Oracle `web/oracle/timecodeOracle.ts` `analyzeEditList` 逐字一致：schema 门 → >500 段 `BOUNDED_INCOMPLETE` → 显式 target 门 → `analyze_witness` → 连续性循环（assertion 外层、假设 id 内层）→ 组装 + hash。
  - 输出为 §6.3 形状 + Oracle 的 `error_code` / `segment_count` + witness 的 `excluded_hypotheses` + T008 的 `run_hash`（共 14 个固定字段，测试锁定字段集）；`user_value_status` 恒为 `USER_VALUE_NOT_MEASURED`；`shortest_witness` 为 None 时输出 `null`，`first_different_picture_frame` 为 None 时 likewise 为 `null`，不填 0、不伪造帧号。
  - 畸形输入永不漏异常：witness 层的 `InvalidWitnessError` / `InvalidDeclarationError`（缺 hint/segment 字段、target 缺失/不支持）与连续性层的 `InvalidContinuityError`（畸形 assertion 对象）一律由 `analyze()` 捕获并映射为 `INVALID_INPUT` 状态 + 原异常 code（`INVALID_DECLARATION` / `INVALID_WITNESS_INPUT` / `TARGET_RATE_REQUIRED` / `INVALID_CONTINUITY_ASSERTION`）；返回的 dict 仍含 `user_value_status` 与可复算的 `run_hash`。
  - `canonical_input(doc)`（公开函数，供独立复算）：语义规范化输入——schema、scenario id、`Declarations.from_dict` 规范化后的 declarations（显示名 rate hint → 规范 id，mode/endpoint 大写）、segments 仅取契约字段（保序）、continuity assertions 仅取契约字段（保序）；`source_kind` / `title` / `notes` / fixtures 的 `expected` 等不消费的字段不影响 hash；畸形值用确定性 `_sanitize`（如 `"<float:1.5>"`）兜底，使 `INVALID_INPUT` 结果也有稳定可复算的 hash。
  - 最终 §7.5 状态以 `WitnessAnalysis.status` 为准（结果比较状态，不是 T006 的候选数量状态）；`valid_hypotheses` 只含存活假设（`{id, rate, mode, endpoint}`，id 字典序）；被剔除的假设进 `excluded_hypotheses`（含错误码），不隐藏。
- [x] 测试：`tests/python/test_canonical.py`（**70 个测试方法**），全部通过。
  - 规范化规则：Fraction 字符串（整数带 `/1`、约分）、int 直通、float 任意位置拒绝、非字符串键拒绝、tuple→list、幂等、key 排序、无空白、UTF-8 中文原文、dict 键顺序无关、SHA-256 已知向量。
  - Hash 合同：格式 `sha256:` + 64 hex；手工 `hashlib` 重建 hash 文档逐字节比对通过；输入 / 结果 / 算法版本三者任一变化 hash 必变；100 次运行完全一致（FS-025 / FS-029 / FS-031 各 100 次）。
  - Hash 敏感性：rate hint、endpoint hint、target 速率、segment 标签、scenario id、assertion 任一变化 hash 必变；不同 fixture hash 必不同。
  - Hash 不敏感性（有意设计）：dict 键顺序、显示名 rate hint（`"29.97"` vs `"30000/1001"`）、`source_kind` / `title` / `notes` / `expected` 等未消费元数据均不改变 hash。
  - analyze 输出：FS-025 全字段与冻结期望一致；**40/40 fixtures** 通过 `analyze()` 与冻结期望逐字段一致（status、hypothesis ids、results、shortest witness、continuity findings、warnings、error_code——DF 跳过标签沿用冻结 S0 映射 `INVALID_DF_LABEL` ↔ `INVALID_TIMECODE`）；FS-029 OFF_GRID 精确分数 `"1000/1001"` 不舍入；FS-037 精确目标帧 `"30000/1001"`；FS-031/FS-033 连续性 `LABEL_SKIP_ONLY`；多假设下同一 assertion 在 DF 下 `LABEL_SKIP_ONLY`、NDF 下 `ACTUAL_FRAME_GAP`；DF 跳过标签的假设被剔除并记录在 `excluded_hypotheses`。
  - INVALID_INPUT 映射：缺 hint 键 → `INVALID_DECLARATION`；缺 segment 字段 → `INVALID_WITNESS_INPUT`；target 缺失 / 不支持 / 显示名 → `TARGET_RATE_REQUIRED`；schema 错误 / 缺失 → `INVALID_TIMECODE`（Oracle 冻结 code）；非 dict 输入 → `INVALID_INPUT`；畸形 assertion（缺 step、float step）→ `INVALID_CONTINUITY_ASSERTION`；全部假设解析失败（FF=99）→ `INVALID_INPUT` / `INVALID_TIMECODE`。
  - 完成定义：hash 可从输入和规范化结果独立复算——测试用 `hashlib` 直接重建 hash 文档比对（含 `INVALID_INPUT` 结果与 canonical JSON 文本 round-trip 后的重算）；输出是 JSON-ready（无 Fraction 残留，`canonical_json` round-trip 相等）；源码扫描锁定 canonical.py / analyze.py 无 `float(` / `round(` / `time.time` / `random` / `datetime` / `uuid`。
- [x] Python 侧 repeat-hash 证据脚本：`evidence/handoffs/P017-T008/repeat-hash-python.py`——40 个 fixtures 各跑 `analyze()` 100 次（hash 100/100 一致）+ 每 fixture 用 `hashlib` 独立重算 + 40 个 hash 两两不同 + canonical JSON round-trip，**40/40 通过**。
- [x] 全量回归：`PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` → **289/289**（T007 完成后的 219 个仍通过 + 本卡 70 个）。
- [x] S0 回归：`verify-fixtures` 仍为 **40/40**；Oracle `repeat-hash` 仍为 **100/100 一致**（`sha256=71c1c95f…`，与 S0 的 hash 相同）。

## 未完成项

- 无。T008 卡片的全部输出与完成定义均已达成（canonical JSON、分数字符串、稳定排序、运行 hash；hash 可从输入和规范化结果独立复算；相同输入 100 次完全一致；不同 rate / endpoint / fixture 影响 hash）。
- 不属本卡：T009 Python 本地 API（见“下一任务 T009 的依赖”）；T008 未实现 `api.py` / `server.py` / UI；`__main__.py` 的 `repeat-hash` 仍是 T003 的 Oracle 路径，未改动（不在允许修改清单内）。

## 修改文件

```text
M  src_py/frameshift/canonical.py
M  src_py/frameshift/analyze.py
A  tests/python/test_canonical.py
A  evidence/handoffs/P017-T008/            (本交接包)
```

完整清单见 `changed_files.txt`；逐文件 SHA-256 见 `SHA256SUMS.txt`（实现 / 测试 / 证据脚本）。
未改动：`src_py/frameshift/rates.py`、`timecode.py`（T002）、`intervals.py`（T004）、`continuity.py`（T005）、`hypotheses.py`（T006）、`witness.py`（T007）、`__main__.py`、`web/oracle/**`（T003 Oracle）、`web/src/**`（UI）、`tests/fixtures/FS-*.json`（冻结）。

## 验收命令与真实结果

执行目录 `/home/hatch/workspace/p017-frameshift/`；退出码见 `exit_codes.txt`（全部为 0）。

| # | 命令 | 退出码 | 真实结果 |
|---|---|---|---|
| 1 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_canonical*.py" -v` | 0 | `Ran 70 tests — OK` |
| 2 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` | 0 | `Ran 289 tests — OK`（含 T007 完成后的 219 个） |
| 3 | `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` | 0 | `verify-fixtures: 40/40 fixtures pass` |
| 4 | `PYTHONPATH=src_py python3 -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100` | 0 | `repeat-hash: 100 runs, 1 distinct SHA-256` / `100/100 identical`，`sha256=71c1c95fef850225ac9664d5e433e87fc2086c71f6fde7d0b6f3c8ed8c98bd93` |
| 5 | `PYTHONPATH=src_py python3 evidence/handoffs/P017-T008/repeat-hash-python.py` | 0 | `repeat-hash-python: 40/40 fixtures pass (100 runs each, independent recomputation OK)` |

关键证据行（命令 5，节选）：

```text
FS-025 PASS 100/100 identical run_hash=sha256:bd341e0b956b2faf672220410251cef3caed299c9c91b63d8f7ca26352470d8c
FS-029 PASS 100/100 identical run_hash=sha256:8b5ddc0fbafb27d9c7c0b5ffae6eb5ab6e6c2a8e2bc3ee2c0faa6d2efbbbfec
FS-031 PASS 100/100 identical run_hash=sha256:37bfa7ec0ecaa3ee40d6b7a5c7b3b1cc2a6b9ff7b7eeff8e7bb6bd3bd3cf
repeat-hash-python: 40/40 fixtures pass (100 runs each, independent recomputation OK)
```

## 日志位置

本包内：

- `stdout.log` / `stderr.log`：命令 1 的完整输出（unittest `-v` 明细写在 stderr，stdout 为空——这是 unittest 的真实行为，不是日志缺失）。
- `stdout-full.log` / `stderr-full.log`：命令 2 的完整输出（同上）。
- `exit_codes.txt`：五个命令的退出码（均为 0）。
- `verify-fixtures.log` / `verify-fixtures.stderr.log`：命令 3 的输出。
- `repeat-hash.log` / `repeat-hash.stderr.log`：命令 4 的输出。
- `repeat-hash-python.log` / `repeat-hash-python.stderr.log`：命令 5 的输出。
- `repeat-hash-python.py`：命令 5 的可复跑脚本。
- `test_summary.json`：测试计数汇总。
- `SHA256SUMS.txt`：实现 / 测试 / 证据脚本文件的 SHA-256（`result_commit.txt` 除外，见下）。

## 已知限制

见 `known_limits.md`（要点：缺 hint 键时 Python 报 `INVALID_INPUT` 而 Oracle 报 `NO_VALID_HYPOTHESIS`——按 T008 任务指令；schema 不匹配沿用 Oracle 冻结 code `INVALID_TIMECODE`；target 必须是规范 rate id，显示名不接受；run_hash 覆盖语义规范化输入而非原始字节；Python 输出是 §6.3/Oracle 字段的超集；亚帧 witness 无法仅通过 hint 模型在 analyze 层触发；DF 跳过标签的 error_code 沿用 S0 映射；`CanonicalError` 刻意不是 `FrameShiftError`；500 段 × 14 假设性能未计时；Windows `NOT_TESTED`）。

## 失败回退点

- 回退：`git revert <result commit>` 或 `git reset --hard d6aaf33`（T007 base commit），即恢复 T007 冻结状态；本卡未创建分支，工作在一个 commit 内（另加一个仅记录 hash 的打包 commit，见下）。
- 回退后 `canonical.py` 与 `analyze.py` 恢复为 5 行空桩，测试与交接包一并消失；T007 的 219 个测试与 40/40 fixtures 不受影响（回退点即 base commit 的实测状态）。
- 不得降级：本卡的回退即整体回到 T007 状态；任何部分修复都不得去掉 `run_hash` 或改用非确定性 JSON 作为发布报告。

## 下一任务 T009 的依赖

- T009（Python loopback API）可直接使用本卡冻结的接口：
  - `frameshift.analyze.analyze(doc) -> dict`：完整 `frameshift.analysis/v1` 分析入口。输入为解析后的 `frameshift.edit-list/v1` dict；返回 JSON-ready dict（14 个固定字段：`schema` / `scenario_id` / `status` / `user_value_status` / `hypothesis_count` / `valid_hypotheses` / `error_code` / `results` / `shortest_witness` / `continuity_findings` / `warnings` / `segment_count` / `excluded_hypotheses` / `run_hash`）。永不为畸形输入 raise——畸形输入返回 `INVALID_INPUT` 状态 + 具体 error_code；`user_value_status` 恒为 `USER_VALUE_NOT_MEASURED`。
  - `frameshift.analyze.canonical_input(doc) -> dict`：供独立复算的规范化输入（schema、scenario id、规范化 declarations、segments 契约字段、continuity assertions 契约字段）；与 `analyze()` 的输出（去掉 `run_hash`）一起可复算 hash。
  - `frameshift.canonical.compute_run_hash(canonical_input, canonical_result) -> str`：`"sha256:<hex>"`；hash 文档为 `{"algorithm_version": CANONICAL_VERSION, "input": ..., "result": ...}`，`CANONICAL_VERSION = "frameshift.canonical/v1"`。
  - `frameshift.canonical.canonical_json(value) -> str` / `canonical_bytes(value) -> bytes` / `canonicalize(value)` / `fraction_str(Fraction)` / `sha256_hex(bytes)` / `CanonicalError`（code `NON_CANONICAL_VALUE`；**不是** `FrameShiftError`，不要用 `except FrameShiftError` 去捕它）。
  - `frameshift.canonical.ANALYSIS_SCHEMA` / `EDIT_LIST_SCHEMA` / `USER_VALUE_STATUS`。
  - 分析层已冻结的下游接口（见 T007 交接）：`witness.analyze_witness` / `WitnessAnalysis` / `ShortestWitness` / `InvalidWitnessError`；`hypotheses.enumerate_hypotheses`；`continuity.classify_assertions`；`intervals.interval_from_labels`。
- T009 注意：
  - API 收到 JSON 文本后用 `json.loads` 解析再调 `analyze(doc)` 即可；不要自己重组 witness/枚举逻辑，不要重写 hash（`run_hash` 已由 `analyze()` 算好）。
  - `analyze()` 的输出可直接 `canonical_json()` 序列化后作为 HTTP 响应体（已是 JSON-ready，无 Fraction 残留）；不要对结果再做 `float` 转换或四舍五入。
  - 40 个冻结 fixtures 的 `analyze()` 输出已与冻结期望逐字段一致（error_code 仅 DF 跳过标签沿用 S0 映射），T009 的 API 测试可用同一组 fixtures 做端到端比对。
  - `run_hash` 的输入不含请求时间、客户端信息或任何 HTTP 层状态；API 不得把这些东西混入传给 `analyze()` 的 doc，否则同一输入在不同请求下 hash 不同。
- T009 验收仍用 `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_api*.py" -v`；全量回归须保持 289 个测试通过。

## 结果 commit 说明

一个文件无法包含其自身所在 commit 的 hash（hash 定点问题：commit hash 由包含该文件的 tree 决定），因此本卡不用 `amend`（T004 的做法会使 `result_commit.txt` 变成 amend 前的旧 hash）。实际做法是两个 commit，不做任何 amend：

1. **T008 工作 commit**（消息即任务要求的格式，含真实测试数）：包含 `canonical.py`、`analyze.py`、测试文件与除 `result_commit.txt` / `changed_files.txt` 外的全部交接包文件。其 hash 即 `result_commit.txt` 所填之值，也是本 HANDOFF 所述“结果 commit”。
2. **打包 commit**（仅新增 `result_commit.txt` 与 `changed_files.txt`，消息 `T008: record result commit hash`）：最终 HEAD；除这两个文件外不改任何内容。

`result_commit.txt` 因此命名的是包含全部 T008 实现与证据的工作 commit（在 `git log` 中可见，是最终 HEAD 的父 commit），而非一个被 amend 替换掉的旧 hash。两个 hash 均记录在 `result_commit.txt` 的注释行与本节，`git log --oneline -3` 可核对。
