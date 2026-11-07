# P017 FrameShift — T013 修复复审报告 REVIEW-R2（FIX-T013 独立复审）

> **审查对象：** `HEAD ab2fabf`（FIX-T013 修复 commit `be776ff` + 记录 commit `ab2fabf`；审查开始与结束时 `git status` 均干净）
> **审查日期：** 2026-11-07（UTC 约 16:38–16:45）
> **审查者工种说明：** 本复审由**全新独立会话**执行，与 T002–T012 全部施工会话、T013 初审会话、FIX-T013 修复会话均不同人/不同会话；审查者**只读审查，不改源码、不提交、不修复**。审查结论与证据由本审查者独立复算负责，未采信修复会话的口头结论——全部门禁命令均为本审查者在本机上重新运行，关键数值均为手工抽查复算；R-04 与 R-08(a) 的新增测试另做了 /tmp 临时副本上的反向验证。未做任何真人评审、真人用户研究；未向 Drive/GitHub 上传；未对外发消息；未启动 T014。
> **审查范围：** FIX-T013 的 41 个文件（`git show --stat be776ff` 实测 41 文件，与交接包清单一致），重点为 R-01 ADR、R-04、R-06、R-08(a)(b)、R-10(a) 的修复代码与新增测试，以及其余 P2 在 `known_limits.md` 中的登记。
> **依据原文：** `P017_PROJECT_BOOK.md v1.0.0`（§5.7）、`P017_IMPLEMENTATION_PLAN.md`、T013 初审报告 `evidence/review/independent-review.md`（P0 0、P1 1 项 R-01、P2 11 项 R-02–R-12）、修复 ADR `evidence/environment/ADR-T013-R01.md`、修复交接 `evidence/handoffs/P017-FIX-T013/HANDOFF.md` 与 `known_limits.md`。

## 结论总览

| 严重度 | 数量 | 定义 |
|---|---|---|
| **P0**（错误结果 / 安全 / 隐私边界破裂） | **0** | — |
| **P1**（规格违反、Oracle 不一致、确定性破坏） | **0** | — |
| **P2**（非阻断的文档 / 健壮性 / 边缘语义问题，需明确登记） | **1 项新增** | R2-01（ADR 文字小笔误，见下） |

**总体判断：R-01 已真正清零，P0/P1 为 0；R-04、R-06、R-08(a)(b)、R-10(a) 五项修复均经本审查者双侧实测与反向验证确认有效；其余 8 项 P2（R-02、R-03、R-05、R-07、R-09、R-10(b)、R-11、R-12）均已在 FIX-T013 `known_limits.md` 中明确登记，R-07 如实记录“36 个变异断言未真实注入”、无伪造注入记录；全部 8 条门禁重跑通过，`run_hash` 仍为 `71c1c95f…`，与 S0 相同；构建产物 JS 哈希变化（`index-DhH0P9eq.js` → `index-DiiNMaeI.js`，258.94 kB）原因已查明，仅为 R-01 UI 文案改动所致，确定性未破。结论：可进 T014。** 唯一新增 P2（R2-01）是 ADR 文中“两条示例”的计数笔误，不阻断 T014，建议在 T014 冻结前以 ADR 附注更正。

## 自动化门禁复跑结果（本审查者实测，全部通过）

执行目录 `/home/hatch/workspace/p017-frameshift/`；Python 用 `PYTHONPATH=src_py python3`。

| # | 命令 | 退出码 | 真实结果（日志行原文） |
|---|---|---|---|
| 1 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python` | **0** | `Ran 441 tests in 2.715s — OK`（434 + 7 新增） |
| 2 | `cd web && npm run test:oracle` | **0** | `Tests 49 passed (49)`（41 + 8 新增：R-04 4 + R-08b 4） |
| 3 | `cd web && npm run typecheck` | **0** | `tsc -b --noEmit` 无报错 |
| 4 | `cd web && npm run test` | **0** | `Tests 25 passed (25)`（24 + 1 新增 R-01 文案测试） |
| 5 | `cd web && npm run build` | **0** | `✓ built in 1.73s`，38 modules；产物 `dist/assets/index-DiiNMaeI.js`（258.94 kB）与 `index-DmFhrijv.css`（4.60 kB）——JS 哈希**变化**，原因见下；CSS 哈希不变 |
| 6 | `cd web && npm run test:e2e` | **0** | `3 passed (5.4s)`（export 2 + full-flow 1，含 §8.4 全部 10 步与 0 外部请求断言） |
| 7 | `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` | **0** | `verify-fixtures: 40/40 fixtures pass` |
| 8 | `PYTHONPATH=src_py python3 -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100` | **0** | `repeat-hash: 100 runs, 1 distinct SHA-256` / `sha256=71c1c95fef850225ac9664d5e433e87fc2086c71f6fde7d0b6f3c8ed8c98bd93` / `100/100 identical`（与 S0 相同，`71c1c95f…` 未变） |
| 9 | `cd web && npm audit --offline`（附加） | **0** | `found 0 vulnerabilities` |

**构建产物哈希变化原因（已查明，非问题）：** JS 由 T011 的 `index-DhH0P9eq.js`（258.35 kB）变为 `index-DiiNMaeI.js`（258.94 kB）。`git show be776ff` 确认本次唯一进入前端 bundle 的改动是 R-01 的 UI 文案（`web/src/api/format.ts` 的 `continuityExplanation` 分支 + `ContinuityPanel.tsx` 规则说明）；无依赖、无算法改动；CSS 哈希不变；本审查者本次重建结果与修复会话落盘的哈希逐字符一致（两次构建同一哈希），重建确定性未破。`test_live_static_asset` 的泛化测试随 441 测试一并通过，未受哈希变化影响。

冒烟服务均已停掉：审查中在 18771 端口起的临时服务已 `kill`，`ss` 确认端口关闭；`pgrep`/`ps` 确认无残留 `frameshift serve` 进程（一次 `pgrep` 命中 56062 系检查命令自身的 shell 命令行，已核实消亡）；`/tmp/r2-rev` 反向验证副本已删除；`git status` 干净（`web/dist` 与 `web/oracle/dist` 为 gitignored 构建产物，不入库；复审中为跑 Oracle 直调而重建的 `web/oracle/dist` 同样不入库）。

## 逐项复核

### 1. R-01 是否真正清零 — **通过，P1 清零**

- **ADR 裁决文字自洽：** `ADR-T013-R01.md` 把 §5.7 修订为“实际画面帧差为正且不等于预期步长；大于预期步长时为真实帧缺失（`missing_picture_frames > 0`），小于预期步长时为短缺（`missing_picture_frames < 0`，即实际经过的画面帧比断言少）”。该定义与冻结行为（fall-through：任何正的非等步长均判 GAP）完全一致，无自相矛盾；其余五分类定义不变的声明与 ADR 正文一致。
- **S0 证据亲自核对：** `evidence/s0/oracle-report.md` §6（冻结语义约定）第 5 条原文确为：“连续性只凭显式 `continuity_assertion` 分类；`missing_picture_frames = actual − expected`（负值表示短缺）；59.94 pair 下奇数预期步长为 `RESOLUTION_INSUFFICIENT`（`missing` 为 null）。”与 ADR 所引一致，逐字无误。注意：S0 文件中该条位于“## 6. 冻结的语义约定”第 5 条（ADR 称“§6.5”），编号表述略有出入但所指条目唯一、内容一致，不构成实质问题。
- **双侧复现（行为未变）：** 本审查者亲自双侧实测，预期 5、实际 2（29.97 NDF `00:00:00:00 → 00:00:00:02`）：
  - Python：`{'classification': 'ACTUAL_FRAME_GAP', 'actual_picture_frame_step': 2, 'expected_picture_frame_step': 5, 'missing_picture_frames': -3, 'label_skip_labels': 0}`；
  - Oracle（`node` 直调重建后的 `web/oracle/dist/timecodeOracle.js`，`classifyContinuity('A', {rate:'30000/1001', mode:'NDF', endpoint:'HALF_OPEN'}, ...)`）：`{"classification":"ACTUAL_FRAME_GAP","missing_picture_frames":-3, ...}`。两侧仍一致，行为未变——ADR 只改文字，算法零改动属实。
- **`format.ts` 的 `continuityExplanation`：** 现位于 `web/src/api/format.ts:74-93`（初审报告所称 `:81` 为修复前行号）。`ACTUAL_FRAME_GAP` 分支按 `missing` 符号区分：`> 0` 为“真实帧缺失”，`< 0` 为“实际经过的画面帧比断言少 N 帧（短缺……），不是真实帧缺失，也不是标签跳过”，未提供时用不分正负的通用表述。三种分支均正确，无“缺失 −3 帧”式自相矛盾表述。
- **`ContinuityPanel.tsx` 传参正确：** `web/src/components/ContinuityPanel.tsx:67-69` 调用 `continuityExplanation(f.classification, f.missing_picture_frames)`，确已传入该断言的 `missing_picture_frames`；面板底部规则说明同步改写为“（项目书 §5.7，经 ADR-T013-R01 修订）：……ACTUAL_FRAME_GAP 为实际步长为正且不等于预期步长（大于时为真实帧缺失，小于时为短缺）”。
- **docstring 与测试注释已注 ADR 编号：** `continuity.py` 模块 docstring 第 5 条改为 ADR 修订后定义，并注明“(PROJECT_BOOK §5.7 as revised by ADR-T013-R01 …)”与 `See evidence/environment/ADR-T013-R01.md`；`test_continuity.py:162-169` 的 `test_fewer_than_expected_is_oracle_gap_with_negative_missing` 注释注明 ADR 编号与短缺语义。原 docstring 中称项目书文字为“narrower”的说法已删除。
- **规格文件字节未动：** `P017_PROJECT_BOOK.md` §5.7（行 325）仍为原字面定义“实际画面帧差大于预期步长”，证实规格文件未被改动，修订载体确为 ADR；`git show --name-only be776ff` 无 `tests/fixtures/`、无 `src_py/frameshift/rates.py` / `timecode.py`、无 `evidence/s0/` 改动。

### 2. R-04 小写 hint — **通过，双侧均严格拒绝**

- **Python 侧亲自双侧实测（非只信测试）：** 对 FS-025 文档分别置 `timecode_mode_hint="ndf"`、`interval_convention_hint="half_open"`（单改与双改三组）调用 `analyze()`，三组均为 `NO_VALID_HYPOTHESIS / DECLARATION_CONFLICT / hypothesis_count=0`；另测 `source_rate_hint="unknown"`（小写）同样为 `NO_VALID_HYPOTHESIS / DECLARATION_CONFLICT / 0`（原 `rate_hint.upper() == UNKNOWN` 已一并去掉，与严格约定一致）。
- **Oracle 侧亲自实测：** 同一输入 `node` 调 `analyzeEditList`，结果 `NO_VALID_HYPOTHESIS / DECLARATION_CONFLICT / 0`，与 Python 完全一致。
- **Python `.upper()` 已去掉：** `hypotheses.py` 的 `Declarations.from_dict` 中 rate/mode/endpoint 三处归一化均已去掉，仅剩 `strip` 空白；docstring 已补记严格约定（FIX-T013 R-04）。剩余的 `.upper()` 仅存于 `hypothesis_id()`（行 288/290）与 `legality_reason()`（行 332）——本审查者核查确认二者不在 hint 路径上：枚举经 `_candidate_modes` / `_candidate_endpoints`（行 507-522，严格 `in (NDF, DF)` / `in (CLOSED, HALF_OPEN)` 全等比较）产生候选后，才以规范值调用 `hypothesis_id`；`known_limits.md` §9 已登记该保留。无残留归一化。
- **Oracle 侧确无大小写归一化：** `web/oracle/` 全仓 grep 无 `toUpperCase` / `toLowerCase`（唯一命中为 `fixturesOracle.test.ts:57` 的注释行，说明严格全等）；`enumerateHypotheses` 为严格全等比较。
- **新增双侧测试存在且通过：** Python `TestLowercaseHints`（`test_hypotheses.py:180` 起，枚举 3 组 + `analyze()` 3 组，含 subTest）；Oracle `fixturesOracle.test.ts:55-110` R-04 组（枚举 3 组 + `analyzeEditList` 1 组，共 4 个 test）。全部门禁中一并通过（Python 441、Oracle 49）。
- **反向验证（见 §反向验证）：** 在 /tmp 副本把三处 `.upper()` 改回去后，`TestLowercaseHints` 4 个测试全部变红（8 个 subTest 失败，`AssertionError: 14 != 0`）——测试确实钉住了修复。

### 3. R-06 文档过期表述 — **通过，151 属实**

- **README：** 状态行已改为 `S0 PASS（T001–T003）+ S1 T004–T012 已完成（Python 测试 434+、Vitest 24、Oracle 41、E2E 3、fixtures 40/40、hash 100/100）；T013 独立审查修复（FIX-T013）已完成，待复审`；E2E 行改为“Playwright（T012 接入并实测 3/3）”；全文件 grep 无“未启动 / 待实现 / 占位 / Skeleton / NOT_IMPLEMENTED / T001 时”残留（仅 `THIRD_PARTY_NOTICES.md:38` 一处历史性括号“（T001 时 0 vulnerabilities……）”，见观察项，非过期陈述）。
- **pyproject.toml：** `description` 已改为 `"FrameShift (P017) — frame-level time semantics and drift forensics lab for AI-generated edit lists."`，无 `Skeleton only (T001); NOT_IMPLEMENTED`；版本仍为 `0.1.0-t001`。
- **`__init__.py`：** docstring 已改为已实现的全流程描述（S0 + S1 各卡）；`__version__` 仍为 `"0.1.0-t001"`，与 `test_skeleton.py:33` 的 `assertTrue(frameshift.__version__.startswith("0.1.0-t001"))` 断言一致（本审查者亲自核对两行）。
- **`THIRD_PARTY_NOTICES.md` 包数 151 属实：** 本审查者亲自数出 `len(json.load(open('web/package-lock.json'))['packages']) == 151`，其中 `node_modules/` 下具名包 150 个，与文件头计数方法一致；Playwright / @types/node 已移入已引入依赖表（`@playwright/test` 1.65.0、playwright 1.65.0、playwright-core 1.65.0，Apache-2.0；`@types/node` 24.19.2，MIT），版本与许可证经核对与 lockfile 一致。
- **`node-shims.d.ts`：** 注释已改为“@types/node IS installed (24.19.2, T012 …)”，无过期表述。

### 4. R-08(a) 服务器 Content-Length — **通过，亲自 curl 冒烟**

- **代码：** `server.py:109-141` 的 `_handle_api` 在 `int(Content-Length)` 前做校验：非数字返回 400 `INVALID_CONTENT_LENGTH`（“Content-Length header is not a valid integer”），负数返回 400 `INVALID_CONTENT_LENGTH`（“must not be negative”），超大仍返回 413。原 `length = int(self.headers.get("Content-Length") or 0)` 已不存在。
- **亲自 curl 冒烟（18771 端口临时服务，已停）：** `curl -H "Content-Length: abc" POST /api/health` → `HTTP/1.1 400 Bad Request` + `{"error":{"code":"INVALID_CONTENT_LENGTH",...}}`；负数 `-5` 同样 400；随后 `GET /api/health` → 200（`status: ok, model_calls: 0, offline: true`）。另用 raw socket 发 `Content-Length: abc` 同样得 400，随后 GET 200——线程未死、服务存活。
- **新增 live 测试存在：** `tests/python/test_api.py:622` `test_live_non_numeric_content_length_400_and_server_survives`（raw socket 发 `abc` → 断言 400 + `INVALID_CONTENT_LENGTH`，随后 GET /api/health → 200），随 441 测试通过。
- **反向验证（见 §反向验证）：** 在 /tmp 副本把校验改回裸 `int(...)` 后，该测试变红（收到的响应为空 `b''`，即处理线程死亡、连接被丢弃，与初审报告的原始缺陷一致）——测试确实钉住了修复。

### 5. R-08(b) Oracle 逆运算往返校验 — **通过**

- **代码：** `web/oracle/timecodeOracle.ts:203-245` 的 `pictureFrameIndexToLabel` 末尾已加往返校验：`parseTimecode(label, rateId, mode)` 解码回的 `pictureFrameIndex` 必须精确等于原索引，否则抛 `OracleError("INVALID_TIMECODE", "picture frame index … does not round-trip through label …")`，与 Python `picture_frame_index_to_timecode` 对称；DF 不动点循环仍为 10000 次，不收敛时不再静默返回错误标签。
- **新增测试存在且通过：** `fixturesOracle.test.ts:112-136` R-08b 组 4 个 test：99h 极端值（10691900 → `99:05:53;12`、21383900 → `99:05:55;02`，与初审审查者手算一致）、29.97 DF、59.94 DF、23.976 NDF 扫掠往返；随 Oracle 49 测试通过。

### 6. R-10(a) Markdown `|` 转义 — **通过**

- **代码：** `io.py:203-210` 新增 `_escape_md_table_cell`，把 `|` 转义为 `\|`（`text.replace("|", "\\|")`，仅转义管道，不改写其他内容）；`io.py:232` 的 Markdown 表格 segment id 插值处已调用该函数。本审查者核查：同一表格行内其余插值均为数值/分数，无需转义；`io.py:260` 的场景 id 插在正文行（非表格），`|` 在该处不破坏结构，不在修复范围内。
- **测试存在且通过：** `tests/python/test_io.py:370` `test_pipe_in_segment_id_is_escaped_in_table`，随 441 测试通过。

### 7. 其余 P2 登记 — **通过，8 项全部明确登记**

`evidence/handoffs/P017-FIX-T013/known_limits.md` §1–§8 逐项登记，接受理由明确：

| 项 | 登记位置 | 接受理由（复审核对） |
|---|---|---|
| R-02 缺 hint 键分歧 | §1 | 已登记行为（T008 §1、交接、docstring），源于 T008 任务卡指令；40 fixtures 无缺键。属实 |
| R-03 error_code 命名分歧 | §2 | 仅 code 字符串不同，三方一致；映射已在 S0 §6.6 冻结；显式映射优化未做、留待终审。属实 |
| R-05 `first_different…=0` 无警示语 | §3 | UI 未改（任务卡只要求登记），建议终审时补解释。属实 |
| R-07 变异测试未真实注入 | §4 | **如实记录“36 个变异断言未真实注入过变异，本卡未伪造注入记录”**；真实注入需在复审临时分支上做。属实，无伪造 |
| R-09 重复 id 与 witness 层 target 显示名 | §5 | 两分歧均写明，未加唯一性校验、未改 `_check_target_rate`；不影响冻结 fixtures。属实 |
| R-10(b) select 无空选项 | §6 | 未加占位 option，fail-closed（服务端报 `TARGET_RATE_REQUIRED`）；(a) 已修已注明。属实 |
| R-11 narrowing_notes / legality_reason 未进 API/UI | §7 | 未加字段（会改 API 输出形状，超出修复卡范围）；现状由 excluded error_code + 解释覆盖。属实 |
| R-12 `Rational.toNumber()` 死代码 | §8 | 未删除（任务卡只要求登记）；建议复审或 T014 时顺手删除。属实 |

另核对 `known_limits.md` §9–§14：R-04 保留例外（rate 显示名归一化、未动）、R-06 保留项（`__version__` 仍为 `0.1.0-t001`、151 计数方法）、Windows `NOT_TESTED`、`USER_VALUE_NOT_MEASURED`、真人参与者 0、未做的事清单，均与实际改动一致。

### 8. 回归与不变性 — **通过（见门禁表）**

8 条门禁全部退出码 0；Python 441/441、Oracle 49/49、typecheck、vitest 25/25、build（JS `index-DiiNMaeI.js` 258.94 kB，与修复会话落盘一致）、E2E 3/3、fixtures 40/40、repeat-hash 100/100 且 sha256 仍为 `71c1c95fef850225ac9664d5e433e87fc2086c71f6fde7d0b6f3c8ed8c98bd93`，与 S0 相同——无 P0/P1 级回归。修复会话的 `exit_codes.txt`（8 行全 0）与本审查者实测一致。

### 9. 反向验证（/tmp 临时副本，仓库未动）— **通过，两项测试均钉住修复**

方法：`tar` 复制仓库到 `/tmp/r2-rev`（排除 `.git` / `node_modules` / `dist`），仅在副本内把修复改回初审前状态，跑对应新增测试；副本事后已删除，仓库 `git status` 全程干净。

| 反向项 | 改回操作 | 结果 |
|---|---|---|
| R-04 | `hypotheses.py` 的 `Declarations.from_dict` 恢复三处 `.upper()`（rate `upper() == UNKNOWN`、mode/endpoint `.upper()`） | `TestLowercaseHints` 4 个测试**变红**（8 个 subTest 失败，`AssertionError: 14 != 0`——小写 hint 又被接受为 14 个假设） |
| R-08(a) | `server.py` 恢复裸 `length = int(self.headers.get("Content-Length") or 0)`，删校验块 | `test_live_non_numeric_content_length_400_and_server_survives` **变红**（收到的响应为空 `b''`，即处理线程抛 `ValueError` 死亡、连接被丢弃，与初审原始缺陷一致） |

结论：两项新增测试均真实钉住修复，不是摆设。R-08(b) 与 R-10(a) 的测试未做反向验证（任务只要求至少抽查两项）；其代码改动本身已逐行核对。

### 10. 停止条件复核 — **通过，未触发**

- 产品仍是“假设枚举 + 最短漂移见证 + 连续性诊断”：FS-025 本审查者实测仍为 `AMBIGUOUS`，7 个合法假设；`verify-fixtures` 40/40 与 E2E §8.4 十步全流程通过；UI 默认全部 `UNKNOWN`、目标帧率必须显式指定（R-10(b) 的 fail-closed 行为仍在）、`UNAMBIGUOUS_WITHIN_MODEL` 仍标注“仅表示模型内一致”。未退化为普通时间码转换器。

### 11. 新问题扫描 — **1 项新增 P2（R2-01），其余通过**

抽查轮次：核心算法（连续性 fall-through、假设枚举严格比较、witness 规则未动——`git show` 确认 `rates.py` / `timecode.py` / fixtures / S0 证据零改动）、隐私边界、接口、依赖。

| 边界 | 核查方法 | 结果 |
|---|---|---|
| 只绑 loopback | `server.py` 的 `validate_bind_host` 仍拒绝 `0.0.0.0` 等；默认 `host="127.0.0.1"`；冒烟服务仅监听 127.0.0.1 | ✓ 通过 |
| 0 外网请求 | `src_py/` 除 server 外无 `urllib`/`requests`/`socket` 直连；`web/src/` 的 `fetch` 仅相对路径 `/api/*`；`evidence/offline/e2e-network-requests.json` 仍为 `external_request_count: 0`；E2E 3/3 通过 | ✓ 通过 |
| 无模型调用 | 冒烟 `GET /api/health` 实测 `model_calls: 0, offline: true` | ✓ 通过 |
| 依赖 | `npm audit --offline` 0 vulnerabilities；lockfile 151 包已数实；无新依赖（`package.json` / `package-lock.json` 未改动） | ✓ 通过 |
| 接口 | `analyze()` 输出形状未变（R-11 字段未加）；`_handle_api` 的 Content-Length 校验对所有 API 请求生效（含 GET，属可接受的严格化） | ✓ 通过 |

#### R2-01 — ADR-T013-R01.md 称 §5.7 有“两条 ACTUAL_FRAME_GAP 示例”，实际只有一条（P2，新增）

- **文件与行号：** `evidence/environment/ADR-T013-R01.md`（“§5.7 的两条 `ACTUAL_FRAME_GAP` 示例（实际 2、预期 1，缺 1 帧）仍成立，不受影响”）；对照 `P017_PROJECT_BOOK.md` §5.7：全文仅 3 处 `ACTUAL_FRAME_GAP`（行 325 定义、行 333 示例、行 387 类型表），其中示例仅行 333 一条（29.97 DF，实际 2、预期 1，缺 1 帧）；“缺 1 帧”全书仅此一处。
- **严重度：P2**（ADR 正文的计数笔误，不影响裁决本身：该唯一示例在新定义下确实仍成立——实际 2 > 预期 1，`missing = +1`；其余五分类定义不变的声明亦不受影响）。
- **建议：** 在 T014 冻结前以 ADR 附注把“两条”更正为“一条”（ADR 本身可追加 dated 附注，不改已冻结的规格文件字节）；或由终审记录该笔误。不阻断 T014。

**观察项（不立项）：**
- `THIRD_PARTY_NOTICES.md:38` 的“（T001 时 0 vulnerabilities，`npm install` / `npm ci --offline` 报告）”是历史性括号（指 T001 时的审计结果），非过期陈述；本审查者本次重跑 `npm audit --offline` 仍为 0 vulnerabilities，实质仍成立，无需改动。
- S0 证据的引用编号：ADR 称“§6.5”，S0 文件实际标题为“## 6. 冻结的语义约定”第 5 条；所指条目唯一、原文逐字一致，仅为编号表述差异，无需改动。
- `hypothesis_id()` / `legality_reason()` 保留的 `.upper()` 不在 hint 路径上（见 §2），`known_limits.md` §9 已登记，无需改动。

## 结论

- **P0：0；P1：0。** 初审唯一 P1（R-01）已由 ADR-T013-R01 真正清零：裁决文字自洽、S0 证据引用逐字属实、双侧行为未变、UI 文案按 `missing` 符号正确区分、docstring 与测试注释已注 ADR 编号、规格文件字节未动。
- **修复项全部确认：** R-04（双侧严格拒绝 + 测试钉住）、R-06（151 包数实、过期文字已清）、R-08(a)（400 + 线程不死 + 测试钉住）、R-08(b)（往返校验 + 4 测试）、R-10(a)（`|` 转义为 `\|` + 测试）均通过。
- **剩余阻断项：无。** 唯一新增问题 R2-01（ADR“两条示例”计数笔误）为 P2，非阻断，建议 T014 冻结前以 ADR 附注更正。
- **是否可进 T014：可以。** 全部 8 条门禁重跑通过，`run_hash` 与 S0 相同（`71c1c95f…`），停止条件未触发，隐私边界 intact。
- **T014 注意：** 保留 `Windows NOT_TESTED` 与 `USER_VALUE_NOT_MEASURED` 标注；R2-01 的 ADR 附注更正可在 T014 时一并处理；R-12 的 `toNumber()` 删除（`known_limits.md` §8 已建议）亦可在 T014 时顺手处理，均非阻断。

## 审查者声明

- 本审查未修改任何源码（`git status` 审查前后均干净）；本报告文件 `evidence/review/re-review.md` 是本次审查唯一的写盘输出，**未提交**，待协调员核验后汇总。
- 本报告中的每个数值（门禁退出码、双侧实测结果、反向验证结果、包数 151）均为本审查者在审查会话内独立运行命令所得，非转述修复日志；修复日志仅用于交叉核对。
- 未发现 P0/P1。新增 P2 共 1 项（R2-01）。
