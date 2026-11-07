# P017-T011 交接包 — S3 JSON 导入 / 导出与 Markdown 报告

> 任务：T011 JSON 导入 / 导出与 Markdown 报告（项目书 §6 / §8.1 第 7 步；实施计划 §1 固定工程决策、§4 文件归属、T011 卡片、§7 交接格式、§8.4 E2E 第 8–9 步）
> Base commit：`6e7895f`（T010，`git log` 实测 `6e7895f35637dc12b2e7d22ca94063c506e1824d`）
> 结果 commit：见 `result_commit.txt`（T011 工作 commit；另见末尾“结果 commit 说明”）
> 日期：2026-11-07；施工员：T011（全新会话）；S3 第三张卡。

## 完成项

- [x] `src_py/frameshift/io.py`（新增，T011 的 io 模块）：严格 JSON 导入 / 三种导出 / 哈希校验，全部为纯函数（无 I/O、无 socket、无模型调用、无墙上时钟、无随机）：
  - `parse_json_text`：str / UTF-8 bytes，拒绝 `NaN` / `Infinity`，错误码 `NOT_UTF8` / `INVALID_JSON`。
  - `load_edit_list` / `load_analysis`：只接受 `frameshift.edit-list/v1` / `frameshift.analysis/v1` 的 JSON 对象（`NOT_A_DOCUMENT` / `WRONG_SCHEMA`）。导入永不改写文档：格式正确但分析会拒绝的清单（坏时间码、冲突声明）照常导入，交给 `analyze()` 判 `INVALID_INPUT`。
  - `export_scenario_json`：原始场景的确定性忠实副本（排序键、无空白、UTF-8 原文）；`export_analysis_json`：`canonical_json` 的规范化分析 JSON；`export_analysis_markdown` / `render_markdown_report`：确定性 Markdown 见证报告模板（见下）。
  - `verify_analysis_hash`（从场景重算哈希比对）与 `reanalyze_matches`（重新分析比哈希）两条互补校验腿；`verify_round_trip` 是 §8.4 第 9 步的一站式调用（重新导入 + 两条腿）。
- [x] Markdown 报告模板扩展（`io.render_markdown_report`；`api.py` 的旧 `_markdown_report` 已删除，`/api/export` 改为委托给它——旧版面的全部行均保留，T009 的测试断言不受影响）：
  - 新增 `## 各假设结果`：每个合法假设一张逐剪辑表（源入/出点画面帧、画面帧数、精确时长分数、累计目标边界、OFF_GRID / 在网格上）+ 总画面帧数 / 总精确时长 / 最终目标边界。
  - 连续性诊断行新增实际步长、预期步长、缺失帧数、标签跳过个数。
  - 最短见证节永不删除：无见证时仍渲染并写明原因；亚帧分歧时加一行说明（不伪造整数帧号）。
  - 新增 `## 如何独立复算`：哈希文档结构、`frameshift.canonical` / `frameshift.analyze.canonical_input` 引用、`USER_VALUE_NOT_MEASURED`。
- [x] `/api/export` 扩展：新增 `format: "scenario"`（原始场景 JSON；也支持 `?format=scenario` 查询参数），与既有的 `"json"` / `"markdown"` 并列；未知格式仍 400 `INVALID_EXPORT_FORMAT`。loopback 安全属性未动（绑定仍在 `server.py`，Host/Origin 检查未动）。
- [x] UI（`web/src/`）：
  - `InputPanel.tsx`：`<input type=file accept=".json,application/json">` 文件导入（`data-testid="import-file-input"` / `"import-message"`）。文件文本经 `format.importEditListText` 检查（1 MiB 上限、JSON 解析、edit-list schema），合法时原样载入文本框，非法时只显示错误、不动文本框内容。
  - `ExportPanel.tsx`：新增“下载原始场景 JSON”（`export-scenario-button`）与“验证导出哈希”（`verify-export-button`：取回导出 JSON，再重新分析当前文档，比对两个 `run_hash` 字符串——UI 不重算帧数学）。下载文件名改用 `format.exportFilename`（`FS-025.analysis.json` / `.report.md` / `.scenario.json`）。
  - `client.ts`：新增 `exportScenario`；`format.ts`：新增 `EDIT_LIST_SCHEMA` / `ANALYSIS_SCHEMA` / `MAX_IMPORT_BYTES`（1 MiB，与 `api.MAX_BODY_BYTES` 一致）、`importEditListText`、`exportFilename`。
- [x] Playwright 真实安装并真实运行（非 CDP 替代）：`@playwright/test@1.65.0` 与 `@types/node@24.19.2` 均从本机 npm 缓存离线安装成功（`npm install --offline`，未联网、未下载浏览器）；E2E 通过 `executablePath` 启动已缓存的 Chromium 158（chromium-1254，备选 1248）。新增 `web/playwright.config.ts`（webServer 自动启动 Python loopback 服务，`reuseExistingServer: true`）与 `npm run test:e2e` 脚本。Spec 命名为 `*.e2e.ts`（`testMatch` 限定），Vitest 默认不拾取，`npm run test` 不受影响。
- [x] E2E `web/tests/e2e/export.e2e.ts`（§8.4 第 8–9 步，`--grep export` 命中 2 个测试）：
  1. FS-025 预设 → 分析 → AMBIGUOUS；UI 导出 JSON / Markdown / 场景三个下载文件并读内容核对（文件名、run_hash、见证分数 `86400000/1001` / `86400/1` / `86400/1001`、首帧 86313、USER_VALUE_NOT_MEASURED、`## 各假设结果`、`## 如何独立复算`）。
  2. 导出的场景 JSON 经 UI 文件输入重新导入 → 文本框载入 → 重新分析 → `run_hash` 与导出一致；“验证导出哈希”按钮显示通过；HTTP 层重新分析同一场景也得到同一哈希。
  3. 错误 schema 与非法 JSON 文件导入均被拒绝并显示明确消息；全程 0 外部网络请求（全部请求均为 `http://127.0.0.1:8765`）。
- [x] 测试：`tests/python/test_io.py`（**52 个测试方法**）+ `web/tests/ui.test.ts` 新增 9 个（导入检查 6 个、导出文件名 3 个；vitest 共 24 个）。
  - 导入：NaN/Infinity/非 UTF-8/非法 JSON/非对象/错 schema/分析 JSON 当场景导入均被拒绝且错误码正确。
  - 场景 round-trip：40/40 fixtures 导出 → 重新导入 → 重新分析，run_hash 全部相同；含 float 的文档仍可导出并哈希一致（忠实副本设计）；中文标签保持 UTF-8 原文。
  - 分析 JSON：解析回 `analyze()` 结果、规范化字节、哈希由测试内手工 `hashlib` + `json.dumps` 重建（不调 `compute_run_hash`），40/40 fixtures 一致。
  - Markdown：FS-025 全部见证字段、全部 7 个假设的逐段精确分数、OFF_GRID 标注；FS-031 连续性步长；UNAMBIGUOUS 与 INVALID_INPUT 报告仍保留最短见证节（不删节）；报告每个字段与一次全新 `analyze()` 逐字段比对。
  - 哈希校验：篡改分数 / 见证 / 存储哈希 / 丢哈希 / 错场景 / 混入 float 均被 `verify_analysis_hash` 拒绝；`verify_round_trip` 对导出文本 verified=True，对篡改文本 verified=False。
  - API：`/api/export` 的 `"scenario"`（body 与 `?format=` 两种）、导出场景重新分析得同一哈希、INVALID_INPUT 文档仍可导出。
- [x] 独立复算证据脚本 `evidence/handoffs/P017-T011/recompute-exports.py`（只用公开 io/analyze 接口 + 原始 `hashlib`/`json`，不调 `compute_run_hash`）：40/40 fixtures 通过（场景 round-trip + 手工哈希重算 + Markdown 逐字段 + `verify_round_trip`）。
- [x] 验收命令全部亲自跑并记录（见下表与日志文件）；全量 Python 回归 **398/398**（T010 的 346 个仍通过 + 本卡 52 个）；S0 回归未动：`verify-fixtures` 40/40、`repeat-hash` 100/100 同一哈希 `71c1c95f…`（与 S0 相同）。
- [x] 构建可复现：两次 `npm run build` 产物哈希相同（`index-DhH0P9eq.js` / `index-DmFhrijv.css`）。

## 未完成项

- 无。T011 卡片的全部输出与完成定义均已达成（导入合法 JSON；导出原始场景、分析 JSON、Markdown 见证报告；JSON round-trip；hash 保持；报告内容与 UI 结果一致；所有导出字段可由独立脚本复算——见 `recompute-exports.py` 40/40）。
- 不属本卡：T012 全量自动化 / E2E / 离线 / 性能门禁（本卡的 `export.e2e.ts` 只覆盖 §8.4 第 8–9 步；T010 的 `e2e-keyboard.mjs` 未动；`test_live_static_asset` 的写死哈希泛化仍是 T012 的事）。

## 修改文件

```text
M  .gitignore                    (仅加一行：web/test-results/)
M  src_py/frameshift/api.py      (export 增加 "scenario"；Markdown 委托给 io.render_markdown_report；删除旧 _markdown_report)
M  tests/python/test_api.py      (仅 1 处：见“超出允许清单的一处修改”)
M  web/package.json              (版本 0.3.0-t011；+ @playwright/test、@types/node；+ test:e2e 脚本)
M  web/package-lock.json         (随上述依赖更新；离线安装)
M  web/src/api/client.ts         (新增 exportScenario)
M  web/src/api/format.ts         (新增 EDIT_LIST_SCHEMA/ANALYSIS_SCHEMA/MAX_IMPORT_BYTES、importEditListText、exportFilename)
M  web/src/components/ExportPanel.tsx  (新增场景导出 + 验证导出哈希按钮；文件名改用 exportFilename)
M  web/src/components/InputPanel.tsx   (新增 JSON 文件导入)
M  web/tests/ui.test.ts          (新增 9 个 T011 测试)
A  src_py/frameshift/io.py
A  tests/python/test_io.py
A  web/playwright.config.ts
A  web/tests/e2e/export.e2e.ts
A  evidence/handoffs/P017-T011/            (本交接包)
```

完整清单见 `changed_files.txt`；逐文件 SHA-256 见 `SHA256SUMS.txt`（实现 / 测试 / 交接文件；`web/dist` 为 gitignored 构建产物，不在清单内）。
未改动：`src_py/frameshift/rates.py`、`timecode.py`（T002）、`intervals.py`（T004）、`continuity.py`（T005）、`hypotheses.py`（T006）、`witness.py`（T007）、`canonical.py` 与 `analyze.py`（T008）、`server.py` / `api.py` 的 loopback 安全属性、`web/oracle/**`（T003 Oracle）、`tests/fixtures/FS-*.json`（冻结）。

### 超出允许清单的一处修改（必须明说）

T009 的 `tests/python/test_api.py::test_live_static_asset` 把 T001 构建产物的内容哈希文件名写死了（`/assets/index-5zxx7FeA.js`，T010 已改为 `index-P8cfK4rl.js`）。本卡重建 UI 后哈希变为 `index-DhH0P9eq.js`，测试即 404。任务指令明确允许这种情况只更新文件名，因此本卡只改了这一行文件名与对应注释（说明 T011 重建），测试意图（静态资源 200）未变，未动任何 Python 产品代码与任何其他测试。T012 应将其泛化为从 `dist/index.html` 读取文件名，不再写死哈希。

## 验收命令与真实结果

执行目录 `/home/hatch/workspace/p017-frameshift/`（web 命令在 `web/` 内）；退出码见 `exit_codes.txt`（全部为 0）。

| # | 命令 | 退出码 | 真实结果 |
|---|---|---|---|
| 1 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_io*.py" -v` | 0 | `Ran 52 tests — OK` |
| 2 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` | 0 | `Ran 398 tests — OK`（T010 的 346 个 + 本卡 52 个） |
| 3 | `cd web && npm run typecheck && npm run test && npm run build` | 0 | typecheck 通过；vitest **24/24**（smoke 1 + ui 23）；Vite build 成功（38 modules；`dist/assets/index-DhH0P9eq.js` 258.35 kB / `index-DmFhrijv.css` 4.60 kB） |
| 4 | `cd web && npm run test:e2e -- --grep export` | 0 | Playwright **2 passed**（export JSON/Markdown/scenario、重新导入并验证哈希；错误文件导入被拒绝） |
| 5 | `PYTHONPATH=src_py python3 evidence/handoffs/P017-T011/recompute-exports.py` | 0 | `recompute-exports: 40/40 fixtures pass` |
| 6 | `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` | 0 | `verify-fixtures: 40/40 fixtures pass` |
| 7 | `PYTHONPATH=src_py python3 -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100` | 0 | `repeat-hash: 100/100 identical`，`sha256=71c1c95f…`（与 S0 相同） |

关键证据行（命令 4，节选自 `e2e-stdout.log`）：

```text
✓  1 tests/e2e/export.e2e.ts:34:3 › export › export JSON/Markdown/scenario, re-import and verify the hash (1.3s)
✓  2 tests/e2e/export.e2e.ts:143:3 › export › export invalid file import is rejected with a message (567ms)

  2 passed (3.8s)
```

关键证据行（命令 5，节选自 `recompute-exports.log`）：

```text
FS-025 PASS
FS-031 PASS
FS-040 PASS
recompute-exports: 40/40 fixtures pass (scenario round-trip + hand hash recomputation + markdown fields + verify_round_trip)
```

## 日志位置

本包内：

- `stdout.log` / `stderr.log`：命令 1 的完整输出（unittest `-v` 明细在 stderr——这是 unittest 的真实行为，不是日志缺失）。
- `stdout-full.log` / `stderr-full.log`：命令 2 的完整输出（同上）。
- `web-stdout.log` / `web-stderr.log`：命令 3 的完整输出（typecheck + vitest 24/24 + build）。
- `e2e-stdout.log` / `e2e-stderr.log`：命令 4 的完整输出（Playwright 2 passed；stderr 为空）。
- `recompute-exports.log` / `recompute-exports.stderr.log`：命令 5 的完整输出（40/40；stderr 为空）。
- `verify-fixtures.log` / `verify-fixtures.stderr.log`：命令 6 的输出。
- `repeat-hash.log` / `repeat-hash.stderr.log`：命令 7 的输出。
- `recompute-exports.py`：命令 5 的可复跑脚本。
- `exit_codes.txt`：七个命令的退出码（均为 0，带命令标签）。
- `commands.txt`：七个命令的原文。
- `test_summary.json`：测试计数汇总。
- `SHA256SUMS.txt`：实现 / 测试 / 交接文件的 SHA-256（`result_commit.txt` 除外，见下）。

## 已知限制

见 `known_limits.md`（要点：Playwright 离线安装、缓存 Chromium 158、真实运行无偏差；`test_live_static_asset` 仍写死构建哈希，待 T012 泛化；UI 下载的 JSON 是 pretty-print，服务端是规范化字节，两者解析后同一文档同一哈希；场景导出是忠实副本而非规范化文档，含 float 的输入仍可导出并哈希一致；两条哈希校验腿互补，缺一不可；Markdown 只含分析结果，输入声明在场景导出中；`npm run test:e2e` 要求先 `npm run build`；Windows `NOT_TESTED`）。

## 失败回退点

- 回退：`git revert <result commit>` 或 `git reset --hard 6e7895f`（T010 base commit），即恢复 T010 冻结状态；本卡未创建分支，工作在一个 commit 内（另加一个仅记录 hash 的打包 commit，见下）。
- 回退后 `io.py` 与 `test_io.py` 消失，`/api/export` 恢复为 T009 的 JSON/Markdown 最小实现，UI 恢复为 T010 的导出面板（无文件导入、无场景导出、无验证按钮），`web/dist` 需重新构建（T010 产物哈希 `index-P8cfK4rl.js`，`test_api.py` 的写死文件名也随之恢复）；T010 的 346 个 Python 测试与 40/40 fixtures 不受影响。
- 不得降级：任何回退或修复都不得删最短见证（Markdown 可简化，但最短见证节必须保留）、不得加 EDL/OTIO/FCPXML、不得读媒体文件、不得放宽 loopback、不得用 float 作真值、不得联网。

## 下一任务 T012 的依赖

- T012（全量自动化、离线与性能门禁）可直接使用本卡的成果：
  - Python：`frameshift.io`（`load_edit_list` / `load_analysis` / `export_scenario_json` / `export_analysis_json` / `render_markdown_report` / `export_analysis_markdown` / `verify_analysis_hash` / `reanalyze_matches` / `verify_round_trip`，错误码见 `IoError.code`）；`/api/export` 现支持 `"json"` / `"markdown"` / `"scenario"`（body 与 `?format=` 两种）。
  - 报告模板：`render_markdown_report(result)`，确定性、无时间戳、最短见证节永不删除。
  - UI：文件导入（`<input type=file>`，`data-testid="import-file-input"`）、场景导出与哈希验证按钮（`export-scenario-button` / `verify-export-button`）；导出文件名规则见 `format.exportFilename`。
  - E2E：Playwright 已装好（`@playwright/test@1.65.0`，离线），`npm run test:e2e` 可用；`web/playwright.config.ts` 用缓存 Chromium（CHROME_PATH 可覆盖）+ webServer 自启 Python 服务；`web/tests/e2e/export.e2e.ts` 覆盖 §8.4 第 8–9 步；T010 的 `e2e-keyboard.mjs`（CDP、无依赖）仍可用。注意：`npm run test:e2e` 要求先 `npm run build`；`test-results/` 已 gitignore。
  - 待 T012 泛化：`tests/python/test_api.py::test_live_static_asset` 仍写死构建哈希（当前 `index-DhH0P9eq.js`），应改为从 `dist/index.html` 读取文件名。
  - 本地运行：`PYTHONPATH=src_py python3 -m frameshift serve --host 127.0.0.1 --port 8765`（本 VM 无裸 `python`，用 `python3`；包未安装，必须加 `PYTHONPATH=src_py`）；浏览器打开 `http://127.0.0.1:8765`，静态根目录为 `web/dist`（本卡已重建，`index-DhH0P9eq.js`）。
  - 验收仍用 `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v`（当前 398 个）与 `cd web && npm run typecheck && npm run test && npm run build && npm run test:e2e`；S0 回归命令见 `commands.txt` 第 6–7 条。

## 结果 commit 说明

一个文件无法包含其自身所在 commit 的 hash（hash 定点问题：commit hash 由包含该文件的 tree 决定），因此本卡不用 `amend`。实际做法是两个 commit，不做任何 amend（沿用 T005–T010 的做法）：

1. **T011 工作 commit**（消息即任务要求的格式，含真实测试数）：包含全部 io 实现、API 扩展、UI、Playwright 配置与测试、独立复算脚本与除 `result_commit.txt` / `changed_files.txt` 外的全部交接包文件。其 hash 即 `result_commit.txt` 所填之值，也是本 HANDOFF 所述“结果 commit”。
2. **打包 commit**（仅新增 `result_commit.txt` 与 `changed_files.txt`，消息 `T011: record result commit hash`）：最终 HEAD；除这两个文件外不改任何内容。

`result_commit.txt` 因此命名的是包含全部 T011 实现与证据的工作 commit（在 `git log` 中可见，是最终 HEAD 的父 commit），而非一个被 amend 替换掉的旧 hash。两个 hash 均记录在 `result_commit.txt` 的注释行与本节，`git log --oneline -3` 可核对。
