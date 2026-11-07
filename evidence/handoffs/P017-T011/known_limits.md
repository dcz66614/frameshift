# P017-T011 已知限制

## 1. Playwright 是真实安装、真实运行（无偏差）

- `@playwright/test@1.65.0` 与 `@types/node@24.19.2` 均从本机 npm 缓存离线安装成功（`npm install --offline`），未联网、未下载浏览器。
- E2E 通过 `executablePath` 启动本机已缓存的 Chromium 158（`~/.cache/ms-playwright/chromium-1254/chrome-linux64/chrome`；备选 chromium-1248），见 `web/playwright.config.ts`。
- `npm run test:e2e -- --grep export` 是真实的 Playwright 运行（2/2 通过），不是 CDP 替代方案。T010 的 `web/tests/e2e-keyboard.mjs` 未动，仍是 T010 的证据脚本。
- `npm run test:e2e` 要求先 `npm run build`：Playwright 的 webServer 启动 Python 服务，服务提供的是已构建的 `web/dist`，不是 Vite 开发服务器。

## 2. `test_live_static_asset` 仍写死构建哈希（T012 的事）

- 本卡重建 UI 后 JS 资产哈希变为 `index-DhH0P9eq.js`，按任务指令只更新了这一处文件名（`tests/python/test_api.py` 内注释同步记录了 T011 重建），测试意图未变。
- 两次 `npm run build` 产物哈希相同（构建可复现），但任何一次 UI 重建仍会改变该哈希；T012 应将其泛化为从 `dist/index.html` 读取文件名。

## 3. UI 下载的 JSON 是 pretty-print（2 空格），服务端的不是

- 浏览器下载的 `.analysis.json` / `.scenario.json` 由客户端 `JSON.stringify(result, null, 2)` 生成，便于人阅读；服务端 `/api/export` 返回的是规范化（无空白、排序键）字节。
- 两者解析后是同一文档、同一 `run_hash`，E2E 的重新导入 + 重新分析已证明（同一哈希）。Python 侧的字节级规范化断言只针对服务端输出。

## 4. 场景导出是忠实副本，不是规范化文档

- `export_scenario_json` 用标准库 `json.dumps`（排序键、无空白、UTF-8 原文），保留输入的全部 JSON 值——包括 float（规范化 JSON 会拒绝 float）。
- 含 float 的输入仍可导出、重新导入并分析到与直接分析完全相同的 `run_hash`，因为 `analyze()` 对被拒输入做确定性 `_sanitize`（见 `test_io.py::test_float_document_round_trips_and_hashes_the_same`）。
- 分析 JSON 导出仍走 `canonical_json`，float 永远进不了分析文档。

## 5. 两条哈希校验腿是互补的，缺一不可

- `reanalyze_matches`（重新分析比哈希）只能发现“存储的哈希本身被改 / 场景不匹配”；结果字段被改、存储哈希仍为真值时它仍返回 True。
- `verify_analysis_hash`（从场景重算哈希）把哈希绑定到导出结果的每个字段，能发现字段篡改。
- `verify_round_trip` 同时跑两条腿，只有两条都通过才算 verified。测试里明确写了这一区分，不要把它当成 bug“修复”掉。

## 6. Markdown 报告只含分析结果，不重复输入声明

- 报告由分析 dict 渲染：场景、状态、假设、逐假设结果表、最短见证、连续性、被剔除假设、警告、错误码、run_hash、独立复算说明。
- 输入声明（目标时间线帧率等）不在分析 dict 里，因此不在报告里；它们在场景导出（`.scenario.json`）中。报告末尾的“如何独立复算”说明了哈希的重建方法。

## 7. 其他

- README 仍写 UI skeleton（T010 已登记，T014 统一处理）；`web/package.json` 版本已升至 `0.3.0-t011`。
- 本卡未实现完整 EDL / OTIO / FCPXML 导入导出，不读媒体文件（按卡片禁止项）。
- `web/test-results/`（Playwright 运行产物）已删除并加入 `.gitignore`；交接包内的 `e2e-stdout.log` 是 E2E 的正式日志。
- Windows `NOT_TESTED`（与之前相同，本 VM 为 Linux）。
