# P017 FrameShift — T013 独立 AI 代码审查报告（S5）

> **审查对象：** `HEAD ac161a8`（T012 通过后的冻结候选 commit；审查开始与结束时 `git status` 均干净）
> **审查日期：** 2026-11-07（UTC 约 16:17–16:35）
> **审查者工种说明：** 本审查由**全新独立会话**执行，与 T002–T012 全部施工会话不同人/不同会话；审查者**只读审查，不改源码、不提交、不修复**。审查结论与证据由本审查者独立复算负责，未采信施工会话的口头结论——全部门禁命令均为本审查者在本机上重新运行，关键数值均为手工抽查复算。未做任何真人评审、真人用户研究；未向 Drive/GitHub 上传；未对外发消息；未启动 T014。
> **审查范围：** `src_py/frameshift/` 全部 12 个模块、`web/oracle/`（TS BigInt Oracle）、`web/src/`（UI）、`tests/`（测试充分性）、`pyproject.toml` / `web/package.json` 与 lockfiles（依赖与许可证）、`evidence/`（证据完整性）。
> **依据原文：** `P017_PROJECT_BOOK.md v1.0.0`（§4–§8 算法契约与 §5.7 分类规则为准）、`P017_IMPLEMENTATION_PLAN.md`（§0.1 审查者边界、§1 固定工程决策、T013 卡片、§8.1–§8.4）、各卡交接包 `evidence/handoffs/P017-T00{4..12}/HANDOFF.md` 与 `known_limits.md`。

## 结论总览

| 严重度 | 数量 | 定义（按任务卡） |
|---|---|---|
| **P0**（错误结果 / 安全 / 隐私边界破裂） | **0** | — |
| **P1**（规格违反、Oracle 不一致、确定性破坏） | **1** | R-01 |
| **P2**（非阻断的文档 / 健壮性 / 边缘语义问题，需明确登记） | **11** | R-02 – R-12 |

**总体判断：核心算法正确、双实现一致、确定性与隐私边界均经独立复算验证通过；无 P0。唯一 P1（R-01）是项目书 §5.7 字面定义与 Python/Oracle 两侧冻结行为之间的矛盾，必须在发布前由一次规格澄清（ADR）裁决——推荐的裁决是修订 §5.7 文字以承认已冻结的 fall-through 语义（该语义已在 S0 证据 `evidence/s0/oracle-report.md` §6.5 中写明），而非改代码。P1 清零前不得进入 T014 发布冻结。**

## 自动化门禁复跑结果（本审查者实测，全部通过）

执行目录 `/home/hatch/workspace/p017-frameshift/`；Python 用 `PYTHONPATH=src_py python3`（`python` 本身在 VM 上不存在，见 T004 ADR）。

| # | 命令 | 退出码 | 真实结果（日志行原文） |
|---|---|---|---|
| 1 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python` | **0** | `Ran 434 tests in 2.656s — OK` |
| 2 | `cd web && npm run typecheck` | **0** | `tsc -b --noEmit` 无报错 |
| 3 | `cd web && npm run test` | **0** | `Test Files 2 passed (2)` / `Tests 24 passed (24)`（`smoke.test.ts` 1 + `ui.test.ts` 23） |
| 4 | `cd web && npm run build` | **0** | `vite v7.3.7 … ✓ built in 2.24s`，38 modules；产物 `dist/assets/index-DhH0P9eq.js`（258.35 kB）与 `index-DmFhrijv.css`（4.60 kB）**与 T011 哈希完全相同**——重建确定性验证通过 |
| 5 | `cd web && npm run test:oracle` | **0** | `Test Files 1 passed (1)` / `Tests 41 passed (41)` |
| 6 | `cd web && npm run test:e2e` | **0** | `3 passed (6.1s)`（`export.e2e.ts` 2 + `full-flow.e2e.ts` 1，含 §8.4 全部 10 步与 0 外部请求断言） |
| 7 | `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` | **0** | `verify-fixtures: 40/40 fixtures pass` |
| 8 | `PYTHONPATH=src_py python3 -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100` | **0** | `repeat-hash: 100 runs, 1 distinct SHA-256` / `sha256=71c1c95fef850225ac9664d5e433e87fc2086c71f6fde7d0b6f3c8ed8c98bd93` / `100/100 identical`（与 S0 记录的 `71c1c95f…` 一致） |
| 9 | `cd web && npm audit --offline`（附加） | **0** | `found 0 vulnerabilities` |

冒烟服务均已停掉：审查中在 18765 端口起的临时服务已 `kill`，`ss` 确认端口关闭；`pgrep` 无残留 `frameshift serve` 进程；`git status` 干净（`web/dist` 为 gitignored 构建产物，不入库）。

## 手工抽查复算（本审查者独立计算，非引用施工日志）

| 抽查项 | 手算 / 复算结果 | 结论 |
|---|---|---|
| 23.976 一小时 | `label_to_picture_frame_index("01:00:00:00","24000/1001","NDF") = 86400`；`duration_seconds(86400) = 18018/5`（= 3603.6 秒） | ✓ 与 §7.1 一致 |
| 29.97 DF 一小时 | `label_to_picture_frame_index("01:00:00;00","30000/1001","DF") = 107892` | ✓ 与 §7.2 一致 |
| 59.94 DF pair 一小时 | `label_to_picture_frame_index("01:00:00;00","60000/1001","DF") = 215784` | ✓ 与实施计划 §6 FS-011 一致 |
| 目标坐标 | 86400 帧 24 → 23.976：`86400000/1001`；23.976 → 23.976：`86400`（即 `86400/1`） | ✓ 精确分数，未四舍五入 |
| `run_hash` 独立复算 | 用 `canonical_input()` + `compute_run_hash()` 对 FS-025 手工重算，与 `analyze()` 返回的 `run_hash` 逐字符相等（`sha256:bd341e0b956b2…`） | ✓ 哈希可独立复算 |
| DF 逆运算压力 | 29.97 DF 与 59.94 DF 各抽 260 个标签索引（含分钟边界）+ 99h 极端值（`10691900 → 99:05:53;12`、`21383900 → 99:05:55;02`）往返全部一致 | ✓ `_invert_df_label_index` 16 次迭代足够（见 R-08b 的 Oracle 侧备注） |
| 最短见证选择顺序 | 29.97、1 段、mode/endpoint UNKNOWN：首对为 `DF|CLOSED` vs `DF|HALF_OPEN`（字典序），前缀 1，边界 `31/1` vs `30/1`，`first_different_picture_frame = 30 = min(31,30)` | ✓ 符合 §5.6 规则 1–3 与 §6.3 的 min 规则 |
| 服务器冒烟（18765 端口） | `--host 0.0.0.0` 拒绝，**真实退出码 2**；`GET /api/health` 200（`model_calls: 0, offline: true`）；`GET /../../etc/passwd` 404；`Host: example.com` 403；`POST /index.html` 404；`POST /api/analyze`（FS-025 式 1h 输入）返回 `hypothesis_count: 7`，边界 `86400000/1001` | ✓ 绑定、Host 检查、遍历防护、分析均如 spec |

## 必须复核的 5 项待复核项——裁决

### 1. T005 边缘语义：`0 < actual < expected` 时的 `ACTUAL_FRAME_GAP`（→ **P1，R-01**）

双侧实测完全一致：预期 5、实际 2（29.97 NDF `00:00:00:00 → 00:00:00:02`）时，Python 与 Oracle 均返回 `ACTUAL_FRAME_GAP`，`missing_picture_frames = -3`。项目书 §5.7 字面定义 GAP 为“实际画面帧差**大于**预期步长”，代码行为与之矛盾。**裁决：不能以“两边一致”直接视为可接受的冻结行为——因为权威契约是项目书原文，而原文被违反。** 但改代码的代价（同步改 Oracle + Python + fixtures + 已冻结的 S0 证据）远大于改文字的代价，且 S0 证据 `evidence/s0/oracle-report.md` §6.5 已把该语义写成冻结约定（“`missing = actual − expected`（负值表示短缺）”），五分类穷举也需要一个兜底分支。因此推荐裁决：**以 ADR 修订 §5.7**，把 `ACTUAL_FRAME_GAP` 定义为“实际步长为正且不等于预期步长（大于时为真实缺失，`missing` 为正；小于时为短缺，`missing` 为负）”，并同步修正 UI 文案（见 R-01 修复建议）。在 ADR 落地前，R-01 保持 P1 阻断。

### 2. T008 缺 hint 键分歧（→ **P2，R-02**）

实测确认：declarations 缺 `interval_convention_hint` 时，Python 返回 `INVALID_INPUT / INVALID_DECLARATION`，Oracle 返回 `NO_VALID_HYPOTHESIS / DECLARATION_CONFLICT`。分歧真实存在，但属于**已登记**行为（T008 `known_limits.md` §1、T008 交接、`analyze.py` 模块 docstring 均写明），且源于 T008 任务卡的明确指令（畸形输入报 `INVALID_INPUT`），40 个冻结 fixtures 均无缺键、不受影响。**裁决：可接受的冻结行为，P2 登记即可**，终审时向 ChatGPT 明示即可，无需改代码。

### 3. FS-012/013/015 `error_code` 命名分歧（→ **P2，R-03**）

实测确认：FS-012（29.97 DF 跳过标签 `00:01:00:00`）Python 返回 `INVALID_INPUT / INVALID_TIMECODE`，Oracle 返回 `INVALID_INPUT / INVALID_DF_LABEL`；FS-013/015 同理。状态、假设排除、witness 缺失三方完全一致，仅 `error_code` 字符串不同；映射已在 S0 证据 `evidence/s0/oracle-report.md` §6.6 中冻结（`INVALID_DF_LABEL ↔ InvalidTimecodeError`），`__main__.py` 的黑盒比对也是按异常类型而非 code 字符串。**裁决：可接受的冻结行为，P2 登记即可**；可选优化是在 `analyze()` 层做一次显式映射以统一对外输出（见 R-03）。

### 4. `test_live_static_asset` 的泛化（→ **已确认通过**）

`tests/python/test_api.py:535-563` 已改为从 `web/dist/index.html` 读取引用的 asset 文件名并逐个真实请求验证，不再写死构建哈希。本审查者重建后（JS 仍为 `index-DhH0P9eq.js`，与 T011 相同）全量 Python 测试 434/434 通过，其中即含该测试。**确认：泛化已完成且有效。**

### 5. 停止条件复核：产品是否仍是“AI 输出歧义分析 + 最短漂移见证”（→ **通过**）

产品交付：未知声明枚举（最多 14 假设，无“最可能”排序）、逐假设精确帧映射、最短漂移见证（最短前缀 + 字典序假设对 + 最早分叉边界）、连续性诊断（仅凭显式断言）、`AMBIGUOUS` 状态；UI 默认全部 `UNKNOWN`，目标帧率必须显式指定；`UNAMBIGUOUS_WITHIN_MODEL` 在 UI 与报告中均标注“仅表示模型内一致，不表示素材本身已被验证”。**结论：未退化为普通时间码转换器，停止条件未触发。**

---

## 逐文件发现清单

### P1

#### R-01 — 项目书 §5.7 字面定义与冻结的 `ACTUAL_FRAME_GAP` fall-through 矛盾

- **文件与行号：** `src_py/frameshift/continuity.py:35`（模块 docstring 第 5 条）、`:288`（`return ACTUAL_FRAME_GAP, actual - expected`）；`web/oracle/timecodeOracle.ts:438`（同款 fall-through）；`web/src/api/format.ts:81`（UI 文案沿用字面定义）。
- **复现步骤：**
  ```python
  PYTHONPATH=src_py python3 -c "
  from frameshift.continuity import classify_continuity
  print(classify_continuity('A','30000/1001|NDF|HALF_OPEN','00:00:00:00','00:00:00:02',5,'30000/1001','NDF').to_dict())"
  # → {'classification': 'ACTUAL_FRAME_GAP', 'actual_picture_frame_step': 2,
  #    'expected_picture_frame_step': 5, 'missing_picture_frames': -3, ...}
  ```
  Oracle 侧同输入亦返回 `ACTUAL_FRAME_GAP / missing -3`（本审查者用 `node` 直接调用 `dist/timecodeOracle.js` 的 `classifyContinuity` 验证）。对照项目书 §5.7：“`ACTUAL_FRAME_GAP`：实际画面帧差**大于**预期步长”——实际 2 < 预期 5，不满足字面定义，却被判为 GAP，且 `missing_picture_frames = -3`（“缺失 −3 帧”自相矛盾）。
- **严重度：P1**（规格违反：权威契约文字与代码行为不一致；发布前必须裁决，不可只用解释性文字豁免）。
- **建议修复（修复会话执行，审查者不改）：** 首选 **ADR 修订规格文字**而非改代码：修订 §5.7，把 `ACTUAL_FRAME_GAP` 定义为“实际步长为正且不等于预期步长；大于时为真实帧缺失（`missing > 0`），小于时为短缺（`missing < 0`）”，与已冻结的 `evidence/s0/oracle-report.md` §6.5（“负值表示短缺”）对齐；同步修正 `web/src/api/format.ts:81` 的 `continuityExplanation`（现为“实际画面帧差大于预期步长：真实帧缺失”，应对 `missing < 0` 的短缺情形另作表述）与 `continuity.py` 模块 docstring；并在 `tests/python/test_continuity.py:162`（`test_fewer_than_expected_is_oracle_gap_with_negative_missing`）旁注明 ADR 编号。若终审裁决改为按 §5.7 字面收窄，则须同步改 Oracle + Python + 受影响的 fixtures/期望并重跑全部门禁（T005 交接已登记此路径）。

### P2

#### R-02 — 缺 hint 键：Python 与 Oracle 状态分歧（已登记，接受冻结行为）

- **文件与行号：** `src_py/frameshift/analyze.py`（模块 docstring“Documented divergences”第 1 条；`Declarations.from_dict` 缺键 raise `InvalidDeclarationError`，`src_py/frameshift/hypotheses.py:227-241` 附近）；`web/oracle/timecodeOracle.ts:enumerateHypotheses`（缺键 → 空候选）。
- **复现步骤：** declarations 缺 `interval_convention_hint` 的 FS 式文档：Python `analyze()` → `INVALID_INPUT / INVALID_DECLARATION`；同一文档 `node` 调 Oracle `analyzeEditList` → `NO_VALID_HYPOTHESIS / DECLARATION_CONFLICT`（本审查者双侧实测）。
- **严重度：P2。建议修复：** 不改代码；把该分歧写入发布说明 / Review Pack 的已知差异表，供终审明示即可（T008 `known_limits.md` §1 已登记）。

#### R-03 — FS-012/013/015 的 `error_code` 命名分歧（已登记，接受冻结行为）

- **文件与行号：** `src_py/frameshift/timecode.py`（被跳过 DF 标签 raise `InvalidTimecodeError`，code `INVALID_TIMECODE`）；`web/oracle/timecodeOracle.ts`（同条件 code `INVALID_DF_LABEL`）；`src_py/frameshift/__main__.py`（黑盒比对按异常类型）。
- **复现步骤：** `analyze()` FS-012（去 `expected` 后）→ `INVALID_INPUT / INVALID_TIMECODE`；Oracle 同输入 → `INVALID_INPUT / INVALID_DF_LABEL`（本审查者双侧实测；fixture `expected.error_code` 为 `INVALID_DF_LABEL`）。
- **严重度：P2。建议修复：** 不改核心；可选在 `analyze()` 层对 DF 跳过标签做一次显式 `INVALID_TIMECODE → INVALID_DF_LABEL` 映射以统一对外输出（T007/T008 交接已登记此选项），或保持现状并在发布说明中登记映射关系。

#### R-04 — 小写 hint 值：Python 归一化接受，Oracle 严格拒绝（未登记的新分歧）

- **文件与行号：** `src_py/frameshift/hypotheses.py:227`（`rate_hint.upper() == UNKNOWN`）、`:238`、`:241`（mode/endpoint hint `.upper()` 归一化）；`web/oracle/timecodeOracle.ts:enumerateHypotheses`（严格全等比较，无归一化）。
- **复现步骤：**
  ```python
  # timecode_mode_hint="ndf"（小写）：Python analyze() → AMBIGUOUS，hypothesis_count=10
  # 同一文档 node 调 Oracle analyzeEditList → NO_VALID_HYPOTHESIS，hypothesis_count=0
  # interval_convention_hint="half_open"（小写）：Oracle 同样 NO_VALID_HYPOTHESIS / DECLARATION_CONFLICT
  ```
  （本审查者双侧实测；显示名 rate hint `"29.97"` 的同类分歧已在 T006 `known_limits.md` §2 登记，但**大小写分歧未被登记**。）
- **严重度：P2**（输入在冻结契约之外——规格 §6.1/§6.2 只列出大写字面值，40 个 fixtures 全用规范大小写，故不影响冻结结果；但属于真实的跨实现不一致，且 Python 的宽容未在用户文档中说明）。
- **建议修复：** 二选一并登记：(a) Oracle 的 `enumerateHypotheses` 同样做大小写归一化；或 (b) Python 侧拒绝非规范大小写的 hint（与 target 速率的严格成员检查一致）。同时在 `Declarations.from_dict` docstring 与 Review Pack 中写明最终约定，并补一个双侧对照测试。

#### R-05 — `first_different_picture_frame` 为 0 时 UI 缺少警示语（冻结语义本身无错）

- **文件与行号：** `src_py/frameshift/witness.py:596` 与 `:600-603`（边界相同但源帧不同时取 `min(in_a, in_b)`）；`web/oracle/timecodeOracle.ts:609`（同规则）；`evidence/s0/oracle-report.md` §6.3（已冻结该规则）；`web/src/components/WitnessPanel.tsx`（“首个不同画面帧”直接显示数值，无解释）。
- **复现步骤：** 23.976 与 29.97 的一小时段（累计边界同为 `86400/1`，源帧不同）→ witness 报告 `first_different_picture_frame = 0`。0 是两侧共同的入点帧，并非“第 0 帧就是错的帧”（T007 `known_limits.md` §2 已警告此误读），但 UI 只显示数字 `0`，无任何说明。
- **严重度：P2。建议修复：** 在 `WitnessPanel` 的该字段旁加一句解释（“该值标记源帧开始分叉的段入点；为 0 时表示分叉始于首段入点，不表示第 0 帧本身错误”），或在 `witnessSummaryText`（`web/src/api/format.ts`）中对该分支补充说明；不改算法。

#### R-06 — 多处文档仍停留在 T001–T004 阶段（过期陈述）

- **文件与行号：**
  - `README.md:4`：状态行仍写“T005 起未启动”；`:30`：E2E 行仍写“Playwright（T012 接入；T001 时 VM 无浏览器）”。
  - `pyproject.toml:8`：`description` 仍为 `"Skeleton only (T001); NOT_IMPLEMENTED."`，版本 `0.1.0-t001`。
  - `src_py/frameshift/__init__.py:3`：docstring 仍为 `"Skeleton package (T001). No algorithm is implemented here yet"`。
  - `THIRD_PARTY_NOTICES.md:5`：仍写“146 个包条目”，实际 lockfile 为 **151** 个包（本审查者实数）；`:36` §4 仍写“Playwright（E2E，T012 接入；T001 时未安装）”，实际已安装 `@playwright/test@1.65.0` 与 `@types/node@24.19.2`（版本表其余条目经核对与 lockfile 一致：react 19.3.1、typescript 5.9.3、vite 7.3.7、vitest 4.1.12、esbuild 0.28.2、rollup 4.68.0；许可证全为 MIT / Apache-2.0 / ISC / BSD-3-Clause / CC-BY-4.0，无 copyleft；`npm audit --offline` 0 vulnerabilities）。
  - `web/oracle/node-shims.d.ts:2`：注释仍写 `"@types/node is NOT installed"`，实际已安装（shim 本身无害，`tsc` 构建通过）。
- **严重度：P2。建议修复：** T014 发布冻结时统一更新上述文字（T010 `known_limits.md` §7 已登记 README 延期至 T014；其余几处一并更新），`THIRD_PARTY_NOTICES.md` 包数改为 151 并把 Playwright / @types/node 移入已引入依赖表。

#### R-07 — 变异测试（§8.3）从未真正注入过变异

- **文件与行号：** `tests/python/test_mutations.py`（36 个测试方法，逐项钉住区分值）；`evidence/handoffs/P017-T012/known_limits.md` §6（施工方已如实记录）。
- **复现 / 核查：** 实施计划 §8.3 要求“至少注入以下变异并证明被自动测试捕获”；实际做法是为每项变异写一个“若变异存在则该测试失败”的精确断言，但**从未真的把 core 算法改坏再跑**（T012 卡面禁止改 core 算法）。36/36 通过只能证明区分值被钉住，不能证明测试会在变异下变红。
- **严重度：P2**（证据方法缺口，非代码缺陷；施工方已诚实登记，未伪造覆盖）。
- **建议修复：** 在修复/复审会话中，于临时分支（不污染冻结 commit）对 §8.3 的 15 项变异逐项做一次真实注入-运行-回滚，记录“注入后测试变红”的日志；或在 Review Pack 中明确标注该方法边界。任选其一即可。

#### R-08 — 两处健壮性小缺口（服务器与 Oracle 逆运算）

- **(a) 文件与行号：** `src_py/frameshift/server.py:107`：`length = int(self.headers.get("Content-Length") or 0)`——`Content-Length` 为非数字（如 `abc`）时 `int()` 抛 `ValueError`，未被捕获，处理线程直接死亡（连接被丢弃；`ThreadingHTTPServer` 本身存活）。**复现：** `curl -H "Content-Length: abc" http://127.0.0.1:<port>/api/health`（loopback 服务）。**建议修复：** 在 `_handle_api` 入口把 `Content-Length` 解析包进 `try`，非法值返回 400 `INVALID_JSON`/`BODY_TOO_LARGE` 族错误而非丢连接。
- **(b) 文件与行号：** `web/oracle/timecodeOracle.ts:215`（`pictureFrameIndexToLabel` 的 DF 逆运算循环 10000 次后**无往返校验**，若不收敛会静默返回错误标签）；对照 Python `src_py/frameshift/timecode.py` 有显式往返校验（不匹配即 raise）。本审查者对 29.97/59.94 DF 各 260 点 + 99h 极端值做 Python 侧往返抽查全部通过，数学上该不动点迭代亦单调收敛，故实际风险极低。
- **严重度：P2（两项合计）。建议修复：** (a) 加 `try/except`；(b) Oracle 逆运算后加一次 `parseTimecode` 往返校验（与 Python 对称），不收敛时抛 `OracleError("INVALID_TIMECODE")`。

#### R-09 — 输入校验缺口：重复 id 与 witness 层的 target 显示名

- **文件与行号：** `src_py/frameshift/witness.py:206-220`（`_check_target_rate` 经 `get_profile` 接受显示名 `"29.97"`）；对照 `src_py/frameshift/analyze.py`（第 3 步目标门只接受 5 个规范 rate id）；`src_py/frameshift/witness.py:_check_segment`（只校验 id 非空，不校验唯一性）；`src_py/frameshift/continuity.py:ContinuityAssertion.from_dict`（同理）。
- **复现步骤：** (1) 两段用同一 `id`（如均为 `C001`）的清单可正常分析，但 `shortest_witness.segment_id` 与 UI 的 `segments.find(s => s.id === ...)` 将产生歧义（取到第一段）。(2) 直接调 `analyze_witness(..., target_timeline_rate="29.97")` 会被接受，而经 `analyze()` 同值会被 `TARGET_RATE_REQUIRED` 拒绝——同一产品两层入口行为不一致。
- **严重度：P2。建议修复：** 在 `analyze()` 入口（或 `_check_segments`）对 segment id 与 assertion id 做唯一性校验，重复时报 `INVALID_INPUT`；`_check_target_rate` 改为与 `analyze()` 一致的规范 id 成员检查（或在 docstring 中明确两层契约差异）。均不影响冻结 fixtures（id 唯一、target 均为规范 id）。

#### R-10 — Markdown 报告与 UI 的两处文本 / 结构小问题

- **(a) 文件与行号：** `src_py/frameshift/io.py:222`（`render_markdown_report` 把 `segment['id']` 原样插进 Markdown 表格）与同文件场景行——segment id 或 scenario id 若含 `|` 会破坏表格结构（属用户可控输入的注入式布局破坏，非安全问题）。
- **(b) 文件与行号：** `web/src/components/InputPanel.tsx:179-185`：目标帧率 `<select>` 没有空选项；粘贴的 JSON 若缺 `target_timeline_rate`，`declarationValue()` 返回 `""`，与任何 option 都不匹配（显示为空白或首选项，视浏览器而定），用户可能误以为已选定——所幸是 fail-closed：提交后服务端返回 `TARGET_RATE_REQUIRED`。
- **严重度：P2。建议修复：** (a) 渲染 Markdown 表格前把 `|` 转义为 `\|`（或在 `_check_segment` 层限制 id 字符集，二选一）；(b) 给目标帧率 select 加一个 `value=""` 的占位 option（如“— 请选择目标时间线帧率（必填）—”）。

#### R-11 — T006 的 `narrowing_notes` / `legality_reason` 未进入 API 输出与 UI

- **文件与行号：** `src_py/frameshift/hypotheses.py:364`（`Hypothesis.to_detail_dict()`，含 `legality_reason` 与 `separator_mismatch`）与 `:444-481`（`EnumerationResult` 含 `narrowing_notes`）；`src_py/frameshift/analyze.py`（组装结果时只取 `id/rate/mode/endpoint`，未透传上述字段）；`web/src/components/HypothesisMatrix.tsx`（只展示 valid/excluded 与 `/api/rates` 的合法组合）。
- **核查：** 项目书 §8.1 步骤 3 要求假设矩阵展示“合法假设卡片、无效组合原因、语法提示冲突”——现状通过 excluded 的 error_code + `errorCodeExplanation` 覆盖了“无效组合原因”，但每条 hint 如何收窄候选集（`narrowing_notes`）与每条合法组合的依据（`legality_reason`）在 API/UI 均不可见。
- **严重度：P2。建议修复：** 在 `analyze()` 输出中增加一个只读的 `hypothesis_details`（或在现有 `valid_hypotheses` 条目上附加 `legality_reason`）并由矩阵展示；或在发布说明中登记“收窄说明仅存在于 Python 层，未暴露给 UI”。不改算法。

#### R-12 — Oracle 中未使用的 `Rational.toNumber()`（死代码，含 float 转换）

- **文件与行号：** `web/oracle/rational.ts:93-95`（`toNumber(): number { return Number(this.n) / Number(this.d); }`）。
- **核查：** 全仓库 grep：`toNumber` 除定义外无任何调用点；它把精确有理数转成 JS `number`（float），虽未进入任何判定路径，但与“禁止 float 作为判定依据”的架构不变量（§9.4）并存于同一文件，易被后人误用。
- **严重度：P2。建议修复：** 删除该方法（或至少加注释标明“仅调试用，禁止在判定路径使用”）。

---

## 逐文件审查覆盖（已读文件清单）

**Python 核心（12/12 全读）：** `rates.py`（284 行）、`timecode.py`（380 行）、`intervals.py`（240 行）、`continuity.py`（426 行）、`hypotheses.py`（719 行）、`witness.py`（734 行）、`canonical.py`、`analyze.py`、`api.py`、`server.py`（261 行）、`io.py`（410 行）、`__main__.py`、`__init__.py`。另读 `pyproject.toml`。

**TS Oracle（全读）：** `web/oracle/rational.ts`（110 行）、`timecodeOracle.ts`（642 行）、`cli.ts`（43 行）、`fixturesOracle.test.ts`（53 行）、`node-shims.d.ts`（19 行）。

**UI（全读）：** `web/src/App.tsx`（276 行）、`main.tsx`、`styles.css`、`api/client.ts`（255 行）、`api/format.ts`（292 行）、`api/presets.ts`（187 行）、`components/` 6 个文件（999 行合计）；`web/package.json`、`package-lock.json`（151 个包）、`vite.config.ts`、`playwright.config.ts`。

**测试与证据（抽查 + 全量复跑）：** `tests/python/` 14 个文件（434 个测试方法）、`tests/fixtures/FS-001…FS-040`（40/40 对照通过）、`tests/fixtures/intervals/IV-001…IV-010`、`web/tests/`（`smoke`/`ui` 24 个）、`web/tests/e2e/`（3 个）、`evidence/s0/oracle-report.md` 与 `S0_REPORT.md`、`evidence/tests/`、`evidence/offline/`（文件访问审计：40 个 fixture JSON，视频文件 0 个；E2E 网络请求 12 个，外部 0 个）、`evidence/performance/performance.csv`（61 行）、各卡 `HANDOFF.md` 与 `known_limits.md`（T004–T012）。

## 隐私与安全边界核查（全部通过）

| 边界（项目书 §11 / §3.2） | 核查方法 | 结果 |
|---|---|---|
| 不读真实视频 / 媒体文件 | 源码 grep：`src_py/` 无 `open(`/媒体路径/解码调用（除服务端静态文件与测试 harness 读 fixture 外）；文件访问审计证据：40 个 fixture JSON，视频文件 0 个 | ✓ 通过 |
| 不联网 | 源码 grep：`src_py/` 无 `urllib`/`requests`/`socket` 直连（仅 `http.server` 本地监听）；UI 只 `fetch` 相对路径 `/api/*`，Vite 代理仅指向 `127.0.0.1:8765`；E2E 拦截 12 个请求，外部 0 个；`npm audit --offline` 0 漏洞 | ✓ 通过 |
| 只绑 loopback | `server.py:validate_bind_host` + 绑定后二次检查；实测 `--host 0.0.0.0` 拒绝（退出码 2）、`Host: example.com` 403、静态遍历 404 | ✓ 通过 |
| 无模型调用 | `GET /api/health` 实测 `model_calls: 0, offline: true`；源码无 LLM SDK、无外部 API 键 | ✓ 通过 |
| hash 不含墙上时钟 / 随机 ID | `canonical.py` + `compute_run_hash` 只覆盖规范化输入、算法版本、规范化结果；FS-025 手工独立复算一致；`repeat-hash` 100/100 同一 SHA-256（`71c1c95f…`，与 S0 相同） | ✓ 通过 |
| 无动态代码执行 | grep：`src_py/frameshift/` 无 `eval(`/`exec(`/`__import__`/`importlib`；输入只做 JSON schema 白名单验证，不执行字段、不动态导入 | ✓ 通过 |
| 输入不写入日志 | `server.py:log_message` 只记方法/路径/状态码/字节数；`api.py` docstring 与实现一致 | ✓ 通过 |

## 测试充分性评价

- **优点：** Python 434 测试覆盖 5 速率 × DF/NDF × 端点 × 连续性 × 假设枚举 × 见证 × 规范化 × API × IO；40 fixtures 全部手算期望、Oracle 与 Python 三方对照；E2E 覆盖 §8.4 全部 10 步；性能目标均有余量通过（fixtures P95 0.474 ms ≤ 250 ms；500 段 × 14 假设 P95 261.704 ms ≤ 2000 ms，见 `evidence/performance/performance.csv`）。
- **缺口（均已记为 P2）：** (1) 变异测试未真实注入（R-07）；(2) 无小写 hint 的双侧对照测试，致 R-04 长期未被发现；(3) 无重复 id、非法 `Content-Length`、Markdown `|` 转义的测试；(4) `__main__.py` 的 `_python_blackbox` 对 `INVALID_INTERVAL` fixture 只核对索引大小，未实际调用 `intervals.py` 的 raise 路径（该路径由 `test_intervals.py` 覆盖，故不单独立项）。
- **已登记事项复核（确认属实，T014 须保留标注）：** Windows 11 未实测（`NOT_TESTED`，全部验收在 Linux VM）；性能数字为本 VM 单次测量（两次运行间 stress P95 波动约 35 ms，结论不受影响）；文件访问审计只覆盖 `analyze()` 的 40 fixtures 运行（服务端静态文件读取未逐文件审计，浏览器端离线性由 E2E 拦截覆盖）；`USER_VALUE_NOT_MEASURED` 全链路保留；真人参与者 0。

## 建议的后续步骤（给协调员）

1. **开修复会话处理 R-01（P1）：** 首选 ADR 修订项目书 §5.7 文字（承认 fall-through 语义，`missing` 可为负表示短缺）+ 修正 `format.ts:81` UI 文案；若裁决为按字面收窄，则同步改 Oracle + Python + fixtures。R-01 未清零不得进 T014。
2. **同批或随后处理 P2：** R-04（大小写约定 + 双侧测试）、R-08(a)（`Content-Length` 容错）、R-06（文档过期文字）建议随修复会话一并处理；R-02/R-03 仅需登记进发布说明；R-05/R-09/R-10/R-11/R-12 可在修复会话中顺手处理，均为小改动。
3. **修复后复审：** 修复会话提交后，另开复审会话重跑本报告“自动化门禁复跑结果”表的全部 8 条命令（及 R-07 的真实变异注入，如采纳），确认 P0/P1 为 0 后方可进 T014。
4. **T014 注意：** 发布时须保留 `Windows NOT_TESTED` 与 `USER_VALUE_NOT_MEASURED` 标注；`THIRD_PARTY_NOTICES.md` 按 R-06 更新后冻结；`README.md` 状态行同步到 T013。

## 审查者声明

- 本审查未修改任何源码（`git status` 审查前后均干净）；本报告文件 `evidence/review/independent-review.md` 是本次审查唯一的写盘输出，**未提交**，待协调员安排修复与复审后统一提交。
- 本报告中的每个数值（门禁退出码、复算结果、双侧分歧）均为本审查者在审查会话内独立运行命令所得，非转述施工日志；施工日志仅用于交叉核对。
- 未发现 P0。P1 共 1 项（R-01），P2 共 11 项（R-02–R-12）。
