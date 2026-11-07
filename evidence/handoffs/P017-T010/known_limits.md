# P017-T010 已知限制（known_limits.md）

## 1. 时间线示意条不按时长比例绘制
`TimelineCompare` 上方的分段示意条是等宽分段（flex 均分），只表示剪辑段顺序与见证段位置，不按时长比例绘制。按比例绘制需要对精确分数做除法、换算为像素宽度，即在 UI 里重算帧数学，项目书 §9.4 禁止。权威视图是其下方的逐剪辑表格（精确分数原文）。这不是缺陷，是有意的架构约束；界面上已用文字说明。

## 2. 导出走 T009 的最小 /api/export 实现
`ExportPanel` 的 JSON 下载与 Markdown 下载直接调用 T009 已有的 `/api/export`（JSON 为规范化分析结果，Markdown 为确定性最小报告）。文件导入（`<input type=file>`）、JSON round-trip 与 hash 保持校验、报告模板扩展属于 T011，不在本卡。

## 3. E2E 用 Space 而不用 Enter 激活按钮（headless-shell CDP 怪癖）
在 `chromium_headless_shell-1248` 经 CDP 派发按键时：Enter 的 keydown/keyup 确实到达页面（监听器能收到、焦点正确），但原生 `<button>` 不产生 click 激活；Space（keyup 时 click）与 Tab（移动焦点）均正常。真实浏览器中 Enter 与 Space 都能激活原生按钮，UI 本身用的是原生按钮，未做任何特殊按键处理。E2E 因此用 Space 激活、Tab 导航，仍是纯键盘流程（无鼠标输入）。该怪癖已在 `web/tests/e2e-keyboard.mjs` 的 `pressSpace` 注释中记录，并经探查脚本复现确认。

## 4. test_live_static_asset 仍写死构建哈希
`tests/python/test_api.py` 的静态资源测试写死 Vite 构建产物的内容哈希文件名（现为 `index-P8cfK4rl.js`）。任何一次 `npm run build`（哪怕只改一行 CSS）都会改变哈希，测试即失败，必须同步更新该行。本卡已因此更新过两次（T001 哈希 → T010 第一版 → 最终版）。T012 应将其泛化为从 `dist/index.html` 读取文件名。`web/dist` 本身是 gitignored 构建产物，不入库；T014 从冻结 commit 重建时须注意此耦合。

## 5. 截图为视口截图，非整页截图
`Page.captureScreenshot` 截取当前视口（宽屏 1280×900、窄屏 390×844），长页面下方内容需滚动查看。截图作为视图证据，表格全部内容由 E2E 的 DOM 断言覆盖（精确分数逐项比对），不依赖截图读数。

## 6. 导出下载未做浏览器端断言
E2E 覆盖了分析、见证、连续性、键盘操作与 0 外部请求，但未断言浏览器下载行为（下载 JSON/Markdown 的点击在 headless-shell 下不产生可直接断言的文件落盘）。导出走的是已测试的 `/api/export` 端点（T009 的 57 个 API 测试 + 本卡的手动冒烟逻辑一致），下载按钮本身只是 Blob 触发；完整的导出/重新导入/hash 校验属于 T011/T012。

## 7. README 与根文档未同步更新
根 `README.md` 仍表述 UI 为 T001 skeleton，未随本卡更新为交互 UI。T014 发布冻结时统一更新文档，不在本卡单独改根文档。

## 8. 未测平台
Windows `NOT_TESTED`（本卡全部实测在 Muse 云 VM Linux 环境：Node v24.22.1、Python 3.12、Chromium headless-shell 1248）。构建产物为纯静态文件 + 标准库 Python 服务，无平台相关代码，但 Windows 实测仍待 T012。

## 9. 性能未计时
40 fixtures 全量分析 P95、500 段压力样例等性能目标（项目书 §10.1）未在本卡计时，属于 T012。
