# P017-FIX-T013 交接包 — T013 独立审查修复（R-01 P1 清零 + P2 处理）

> 任务：FIX-T013，处理 T013 独立审查报告（`evidence/review/independent-review.md`，
> P0 0 项、P1 1 项 R-01、P2 11 项 R-02–R-12）的唯一 P1 及顺手修的 3 个 P2，
> 其余 P2 登记为非阻断已知项。
> Base commit：`ac161a8`（T012，`git log` 实测 `ac161a8…`）
> 审查报告：审查者全新独立会话撰写，本卡将其一并提交（此前 untracked）。
> 日期：2026-11-07；施工员：FIX-T013（全新会话）；零真人、零模型调用、零外网。
> 结果 commit：见末尾“结果 commit 说明”（本交接包写完后提交）。

## 完成项

- [x] **R-01（P1，清零）**：写 ADR `evidence/environment/ADR-T013-R01.md`，裁决修订
  §5.7 文字——`ACTUAL_FRAME_GAP` 定义为“实际步长为正且不等于预期步长；
  大于时为真实帧缺失（`missing > 0`），小于时为短缺（`missing < 0`）”。
  亲自核对 S0 证据 `evidence/s0/oracle-report.md` §6.5 第 5 条原文
  （“`missing_picture_frames = actual − expected`（负值表示短缺）”）确已如此记载。
  规格文件字节未改动（`P017_PROJECT_BOOK.md` / `P017_IMPLEMENTATION_PLAN.md` /
  Drive 规格均未动），本 ADR 即为修订记录，终审时以 ADR 为准。
  同步修正：`web/src/api/format.ts` 的 `continuityExplanation` 新增可选 `missing`
  参数（`> 0` 真实帧缺失、` < 0` 短缺并写明比断言少几帧、未提供时通用表述），
  调用方 `ContinuityPanel.tsx` 传入 `f.missing_picture_frames`，面板底部规则说明
  同步改写；`continuity.py` 模块 docstring 第 5 条改为 ADR 修订后定义；
  `test_continuity.py:162` 注释注明 ADR 编号。**算法代码零改动**。
- [x] **R-04（P2，小写 hint 双侧不一致，修好）**：约定 Python 向 Oracle 看齐——
  严格拒绝小写 hint。`Declarations.from_dict` 去掉 mode/endpoint 的 `.upper()`
  与 rate 的 `.upper() == UNKNOWN` 比较（只 strip 空白）；小写 hint 原样保留，
  枚举时匹配不到候选，报 `NO_VALID_HYPOTHESIS / DECLARATION_CONFLICT`，与 Oracle
  严格全等比较一致。Oracle 侧核查无例外（`web/oracle/` 全仓 grep 无
  `toUpperCase` / `toLowerCase`）。`analyze.py` docstring 补记该约定。
  双侧补测试：Python `TestLowercaseHints`（枚举 3 组 + `analyze()` 3 组）与 Oracle
  `fixturesOracle.test.ts` R-04 组（枚举 3 组 + `analyzeEditList` 3 组）。
  保留：rate hint 显示名归一化（`"29.97"` → `"30000/1001"`，T006 已登记分歧）
  未动；`hypothesis_id()` 构造函数的 `.upper()` 不在 hint 路径上，未动。
- [x] **R-06（P2，文档过期，逐项修正，只改文字）**：README 状态行改为
  S0 PASS + T004–T012 已完成 + T013 修复待复审；E2E 行改为“Playwright（T012
  接入并实测 3/3）”；目录结构与阶段状态的 T005–T009 待实现/占位表述同步到
  T012 完成态；`pyproject.toml` description 去掉 `Skeleton only (T001);
  NOT_IMPLEMENTED`；`__init__.py` docstring 改为已实现的全流程描述
  （`__version__` 仍为 `"0.1.0-t001"`，`test_skeleton.py:33` 断言其前缀）；
  `THIRD_PARTY_NOTICES.md` 包数 146 → **151**（亲自数出：
  `len(json.load(open('web/package-lock.json'))['packages']) == 151`，含根条目，
  其中 150 个为 `node_modules/` 下具名包；计数方法已写入文件头），
  Playwright / @types/node 移入已引入依赖表（`@playwright/test` 1.65.0
  Apache-2.0、playwright 1.65.0 Apache-2.0、playwright-core 1.65.0 Apache-2.0、
  `@types/node` 24.19.2 MIT，版本与许可证均取自 lockfile）；
  `web/oracle/node-shims.d.ts` 注释改为“@types/node 已安装（24.19.2）”。
- [x] **R-08(a)（P2，server 健壮性，修好）**：`server.py` 的 `_handle_api` 在
  `int(Content-Length)` 前做校验：非数字或负数返回 400 `INVALID_CONTENT_LENGTH`
 （不再让处理线程抛 `ValueError` 死亡），超大仍返回 413。新增 live server 测试
  `test_live_non_numeric_content_length_400_and_server_survives`（raw socket 发
  `Content-Length: abc` → 400，随后 `GET /api/health` → 200）。
- [x] **R-08(b)（P2，Oracle 逆运算往返校验，补上）**：`pictureFrameIndexToLabel`
  末尾加往返校验（与 Python `picture_frame_index_to_timecode` 对称）：解码回的
  标签必须精确映射回原索引，否则抛 `OracleError("INVALID_TIMECODE")`。
  Oracle 侧补 4 个往返测试：99h 极端值（10691900 → `99:05:53;12`、
  21383900 → `99:05:55;02`，与审查者手算一致）、29.97 DF、59.94 DF、23.976 NDF
  扫掠往返。
- [x] **R-10(a)（P2，Markdown 报告 `|` 破表，顺手修掉）**：`io.py` 新增
  `_escape_md_table_cell`，segment id 中的 `|` 转义为 `\|`（一行转义），
  并有测试 `test_pipe_in_segment_id_is_escaped_in_table` 钉住。
- [x] **其余 P2 登记为非阻断已知项（不改代码）**：R-02、R-03、R-05、R-07、R-09、
  R-10(b)、R-11、R-12，接受理由逐项写进本交接包 `known_limits.md` §1–§8。
  其中 R-07 如实记录现状：36 个变异断言未真实注入过变异，本卡未伪造注入记录。
- [x] **停止条件复核（未触发）**：产品仍是“假设枚举 + 最短漂移见证 + 连续性诊断”，
  不是普通时间码转换器——FS-025 仍为 `AMBIGUOUS`（7 个合法假设），
  `verify-fixtures` 40/40 与 E2E §8.4 十步全流程均通过；UI 默认全部 `UNKNOWN`、
  目标帧率必须显式指定、`UNAMBIGUOUS_WITHIN_MODEL` 仍标注“仅表示模型内一致”。
- [x] **证据目录**：本交接包内有全部验收命令的完整 stdout/stderr 日志与
  `exit_codes.txt`（全部为 0）；`evidence/environment/ADR-T013-R01.md`；
  E2E 重写 `evidence/offline/e2e-network-requests.json`（仅 JS 资产哈希随 R-01
  文案改动而更新，外部请求仍为 0）。

## 未完成项

- 无。本卡的全部修复项（R-01、R-04、R-06、R-08(a)、R-08(b)、R-10(a)）与登记项
  （R-02、R-03、R-05、R-07、R-09、R-10(b)、R-11、R-12）均已完成；P0/P1 为 0。
- 不属本卡：T013 复审（另开会话重跑门禁）、T014 发布冻结与证据归档；
  Windows `NOT_TESTED`；`USER_VALUE_NOT_MEASURED` 保留。

## 修改文件

```text
A  evidence/environment/ADR-T013-R01.md        (R-01 裁决：修订 §5.7 文字)
A  evidence/review/independent-review.md       (T013 审查报告原文，一并提交)
M  README.md                                   (R-06：状态/阶段/E2E 行同步到 T012)
M  THIRD_PARTY_NOTICES.md                      (R-06：151 包 + Playwright/@types/node 已引入)
M  pyproject.toml                              (R-06：去掉 Skeleton/NOT_IMPLEMENTED 描述)
M  src_py/frameshift/__init__.py               (R-06：docstring 改为已实现描述)
M  src_py/frameshift/analyze.py                (R-04：docstring 补记严格 hint 约定)
M  src_py/frameshift/continuity.py             (R-01：docstring 第 5 条按 ADR 改写)
M  src_py/frameshift/hypotheses.py             (R-04：去掉 hint 大小写归一化 + docstring)
M  src_py/frameshift/io.py                     (R-10a：Markdown 表格 | 转义)
M  src_py/frameshift/server.py                 (R-08a：Content-Length 校验后 400)
M  tests/python/test_api.py                    (R-08a：live 400 + 服务存活测试)
M  tests/python/test_continuity.py             (R-01：注释注明 ADR 编号)
M  tests/python/test_hypotheses.py             (R-04：TestLowercaseHints + from_dict 测试改写)
M  tests/python/test_io.py                     (R-10a：| 转义测试)
M  web/oracle/fixturesOracle.test.ts           (R-04 双侧测试 + R-08b 往返测试)
M  web/oracle/node-shims.d.ts                  (R-06：注释改 @types/node 已安装)
M  web/oracle/timecodeOracle.ts                (R-08b：pictureFrameIndexToLabel 往返校验)
M  web/src/api/format.ts                       (R-01：continuityExplanation 按 missing 分支)
M  web/src/components/ContinuityPanel.tsx      (R-01：传入 missing + 规则说明同步)
M  web/tests/ui.test.ts                        (R-01：缺失/短缺文案测试)
M  evidence/offline/e2e-network-requests.json  (E2E 测试自动重写：JS 资产哈希更新)
A  evidence/handoffs/P017-FIX-T013/            (本交接包：HANDOFF.md + known_limits.md + 日志)
```

完整清单以提交时的 `git show --stat` 为准。未改动：S0 冻结内核 `rates.py`、
`timecode.py`；`tests/fixtures/FS-*.json`（冻结）；`evidence/s0/`；
`~/workspace/P017_PROJECT_BOOK.md` / `P017_IMPLEMENTATION_PLAN.md`（规格文件字节未动）；
`web/package.json` / `web/package-lock.json`（无新依赖）；`web/dist` 与
`web/oracle/dist` 为 gitignored 构建产物，不入库。

## 验收命令与真实结果

执行目录 `/home/hatch/workspace/p017-frameshift/`（web 命令在 `web/` 内）；退出码见
本交接包 `exit_codes.txt`（全部为 0）。以下为重跑落盘后的真实结果（日志文件在
本交接包内）。

| # | 命令 | 退出码 | 真实结果 |
|---|---|---|---|
| 1 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` | 0 | `Ran 441 tests in 2.630s — OK`（434 + 7 新增：R-04 枚举/分析 4 + from_dict 拆分 1 + R-08a server 1 + R-10a io 1） |
| 2 | `cd web && npm run test:oracle` | 0 | `Test Files 1 passed (1)` / `Tests 49 passed (49)`（41 + 8 新增：R-04 4 + R-08b 4） |
| 3 | `cd web && npm run typecheck` | 0 | `tsc -b --noEmit` 无报错 |
| 4 | `cd web && npm run test` | 0 | `Test Files 2 passed (2)` / `Tests 25 passed (25)`（24 + 1 新增 R-01 文案测试） |
| 5 | `cd web && npm run build` | 0 | `✓ built in 1.73s`，38 modules；产物 `dist/assets/index-DiiNMaeI.js`（258.94 kB）与 `index-DmFhrijv.css`（4.60 kB）。JS 哈希**变化**（T011 的 `index-DhH0P9eq.js` → `index-DiiNMaeI.js`），原因为 R-01 的 UI 文案改动（`format.ts` + `ContinuityPanel.tsx`）；CSS 哈希不变。两次构建哈希一致，确定性未破。 |
| 6 | `cd web && npm run test:e2e` | 0 | `3 passed (5.1s)`（export 2 + full-flow 1） |
| 7 | `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` | 0 | `verify-fixtures: 40/40 fixtures pass` |
| 8 | `PYTHONPATH=src_py python3 -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100` | 0 | `repeat-hash: 100 runs, 1 distinct SHA-256` / `sha256=71c1c95fef850225ac9664d5e433e87fc2086c71f6fde7d0b6f3c8ed8c98bd93` / `100/100 identical`（与 S0 相同，`71c1c95f…` 未变） |

关键证据行（节选自落盘日志）：

```text
# python-stderr.log 尾部
Ran 441 tests in 2.630s
OK
# oracle-stdout.log
Test Files 1 passed (1) / Tests 49 passed (49)
# web-test-stdout.log
Test Files 2 passed (2) / Tests 25 passed (25)
# web-build-stdout.log
dist/assets/index-DiiNMaeI.js   258.94 kB │ gzip:  80.88 kB
✓ built in 1.73s
# e2e-stdout.log
  3 passed (5.1s)
# verify-fixtures.log
verify-fixtures: 40/40 fixtures pass
# repeat-hash.log
repeat-hash: 100 runs, 1 distinct SHA-256
repeat-hash: sha256=71c1c95fef850225ac9664d5e433e87fc2086c71f6fde7d0b6f3c8ed8c98bd93
repeat-hash: 100/100 identical
```

## 针对性验证（真实命令输出）

### R-01 复现输入（预期 5、实际 2）——行为不变，只改文字

```text
# Python
R-01 Python: {'id': 'A', 'hypothesis_id': '30000/1001|NDF|HALF_OPEN',
  'classification': 'ACTUAL_FRAME_GAP', 'actual_picture_frame_step': 2,
  'expected_picture_frame_step': 5, 'missing_picture_frames': -3, 'label_skip_labels': 0}
# Oracle（node 直调重建后的 web/oracle/dist/timecodeOracle.js）
R-01 Oracle: {"id":"A","hypothesis_id":"30000/1001|NDF|HALF_OPEN",
  "actual_picture_frame_step":2,"expected_picture_frame_step":5,"label_skip_labels":0,
  "classification":"ACTUAL_FRAME_GAP","missing_picture_frames":-3}
```

### R-04 小写 hint 双侧一致（均拒绝）

```text
# Python analyze() 与 Oracle analyzeEditList()，同一输入
# （timecode_mode_hint="ndf"，interval_convention_hint="half_open"）
R-04 Python lowercase: NO_VALID_HYPOTHESIS DECLARATION_CONFLICT 0
R-04 Oracle lowercase: NO_VALID_HYPOTHESIS DECLARATION_CONFLICT 0
```

（注：首次 node 直调 `classifyContinuity` 时我误用了 Python 式签名字符串参数，
报 `OracleError: unknown rate 'undefined'`；查到正确签名为
`classifyContinuity(id, hypothesis对象, from, to, expected)` 后重调成功。
该报错是我调用方式错，不是 Oracle 缺陷。）

### R-08(a) curl 冒烟（18766 端口临时服务，已停，端口已空）

```text
HTTP/1.1 400 Bad Request
{"error":{"code":"INVALID_CONTENT_LENGTH","message":"Content-Length header is not a valid integer"}}
# 随后 GET /api/health → 200，{"status":"ok","model_calls":0,"offline":true,...}
# 服务已停；ss 确认 18766 端口关闭。
```

## 结果 commit 说明

- 提交信息：`FIX-T013: R-01 ADR + R-04/R-06/R-08(a) fixes, P0/P1=0`
- 提交内容：上述全部改动（含审查报告 `evidence/review/independent-review.md`），
  `git status` 提交前干净、无后台进程残留（18766 临时服务已停）。
- `run_hash`：`71c1c95fef850225ac9664d5e433e87fc2086c71f6fde7d0b6f3c8ed8c98bd93`
  （与 S0 相同，未变化，符合停止条件）。
- 构建产物哈希变化说明：JS 由 `index-DhH0P9eq.js` 变为 `index-DiiNMaeI.js`
  （258.35 kB → 258.94 kB），唯一原因是 R-01 的 UI 文案改动；CSS 不变；
  两次构建哈希一致。
