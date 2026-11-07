# P017-T010 交接包 — S3 React / TypeScript 交互 UI

> 任务：T010 React / TypeScript 交互 UI（项目书 §8 / §9.4；实施计划 §1 固定工程决策、§4 文件归属、T010 卡片、§7 交接格式）
> Base commit：`cc7ee8d`（T009，`git log` 实测 `cc7ee8d5a944c308f4f816c851b35d32183138d4`）
> 结果 commit：见 `result_commit.txt`（T010 工作 commit；另见末尾“结果 commit 说明”）
> 日期：2026-11-07；施工员：T010（全新会话）；S3 第二张卡。

## 完成项

- [x] `web/src/api/client.ts` 由 T001 空桩替换为完整类型化 API 客户端（同源相对 fetch，只调 127.0.0.1 本地 API；vite dev/preview 的 `/api` 代理指向同一服务）：
  - `GET /api/health`、`GET /api/rates`、`POST /api/validate`、`POST /api/analyze`、`POST /api/export`（JSON 与 Markdown；Markdown 返回原始 `text/markdown`，不是 JSON——初版误按 JSON 解析，已按 `api.py` 原文修正）。
  - 传输错误映射为 `ApiError`（HTTP 状态 + `INVALID_JSON` / `FORBIDDEN_HOST` 等码）；网络不通时给出本地服务启动命令。
- [x] `web/src/api/format.ts`（新增）：纯展示格式化 helpers——只格式化 API 已返回的值，不做时间码解析、不做帧运算、不用 float：精确分数原样输出；状态解释（AMBIGUOUS 不猜测、不推荐“最可能”；UNAMBIGUOUS_WITHIN_MODEL 仅模型内一致）；连续性分类解释；错误码解释（含 59.94 frame-pair 规则）；`applyDeclaration`（只改 JSON 的一个声明字段）；`buildSummary`（可复制摘要）。
- [x] `web/src/api/presets.ts`（新增）：7 个内置预设场景（FS-025 / FS-027 / FS-028 / FS-031 / FS-032 / FS-038 + 空白 UNKNOWN 模板），逐字节等同于 T003 冻结 fixtures 的输入部分（去掉 `expected`/`notes`），由 `web/tests/ui.test.ts` 逐个比对锁定。
- [x] 六个组件（`web/src/components/`，全部只展示 API 结果）：
  - `InputPanel.tsx`：预设场景、声明下拉框（默认全 UNKNOWN；目标时间线帧率必填）、JSON 粘贴、Ctrl+Enter 分析、仅校验按钮。
  - `HypothesisMatrix.tsx`：合法假设卡片（点击选中，`aria-pressed`）、被剔除假设及错误码、7 个合法速率/制式组合（/api/rates）、`SEPARATOR_STYLE_MISMATCH` 等警告。
  - `TimelineCompare.tsx`：选中假设的逐剪辑表（源入/出点画面帧、画面帧数、精确时长分数、累计目标边界精确分数、OFF_GRID 文字标注）、各假设最终目标边界清单、等宽分段示意条（明确声明不按时长比例绘制——按比例需要对精确分数做除法，即在 UI 里重算帧数学，§9.4 禁止）。
  - `WitnessPanel.tsx`：最短见证左右对照（两侧精确边界、差值、首个不同画面帧、亚帧分歧文字说明）、点击见证段后显示该段两种解释的精确分数对照表。
  - `ContinuityPanel.tsx`：连续性断言分类表（LABEL_SKIP_ONLY / ACTUAL_FRAME_GAP 等 + 文字含义）；无断言时明确显示 NOT_ASSERTED，不作真实帧缺失判断。
  - `ExportPanel.tsx`：经 `/api/export` 下载 JSON 结果与 Markdown 报告、复制摘要（`buildSummary`）、运行哈希展示。
- [x] `web/src/App.tsx`：§8.1 页面结构（顶栏状态：离线状态、规格/API/分析版本、当前结果状态、USER_VALUE_NOT_MEASURED）→ 输入 → 假设矩阵 → 时间线对照 → 最短见证 → 连续性诊断 → 导出；分析后自动选中见证假设 A；原生按钮/下拉框/文本框（Tab 导航、Space 激活、Ctrl+Enter 分析）；状态不只靠颜色区分；窄屏（≤900px）单列，时间线表格保留为文本等价视图，精确分数不隐藏。
- [x] `web/src/styles.css`：深色后期制作实验室风格（§8.3）；`web/index.html` 标题去掉 “— skeleton”；`web/package.json` 版本 `0.2.0-t010`；`web/vite.config.ts` 增加 `/api` → `127.0.0.1:8765` 的 dev/preview 代理（生产构建由同一 Python 服务同源提供，代理不影响）；`web/src/vite-env.d.ts`（`vite/client` 类型，供 `?raw` 导入）。
- [x] 测试：`web/tests/ui.test.ts`（**14 个测试方法**，+ T001 smoke 1 个 = **15/15**）：展示 helpers、预设与冻结 fixtures 逐字节一致、§9.4 静态守卫（`web/src/**` 无 `parseFloat` / `parseInt` / `Number(` / `Math.` / `toFixed` / `toPrecision`）。
- [x] 键盘 E2E + 截图：`web/tests/e2e-keyboard.mjs`（Node 内置 fetch/WebSocket 直连 CDP，无 Playwright 安装、无新增依赖、无网络）驱动本机缓存的 headless Chromium（chromium_headless_shell-1248），对真实构建 + 真实 Python 服务执行 **20/20 检查通过**（见 `e2e-keyboard.log`）：Tab 移动焦点、Space 激活预设/分析/假设按钮、Ctrl+Enter 重分析、FS-025 AMBIGUOUS（见证边界 `86400000/1001` vs `86400/1`、差值 `86400/1001`、首个不同帧 86313、假设 7 个、run_hash）、FS-031 `LABEL_SKIP_ONLY`、FS-032 `ACTUAL_FRAME_GAP`、窄屏 390px 仍显示精确分数、全程 0 外部网络请求（10 个请求全部是 `127.0.0.1:8765`）。截图见 `screenshots/`（已目视核对：宽屏 FS-025 / FS-031 / FS-032、窄屏 FS-025）。
- [x] 验收命令全部亲自跑并记录（见下表与 `stdout.log` / `stderr.log` / `exit_codes.txt`）。
- [x] 全量 Python 回归：`PYTHONPATH=src_py python3 -m unittest discover -s tests/python` → **346/346 OK**（日志见 `python-regression-stdout.log` / `python-regression-stderr.log`）。
- [x] 构建可复现：两次 `npm run build` 产物哈希相同（`index-P8cfK4rl.js` / `index-DmFhrijv.css`）。

## 未完成项

- 无。T010 卡片的全部输出与完成定义均已达成（声明输入、假设矩阵、时间线对照、最短见证、连续性诊断；UI 只展示 API 结果；精确分数可见；窄屏有文本等价视图）。
- 不属本卡：T011 导入导出与报告（本卡导出走 T009 已有的 `/api/export` 最小实现；文件导入 <input type=file>、报告模板扩展、JSON round-trip hash 校验由 T011 做）；T012 全量 E2E / 离线 / 性能门禁（本卡的 `web/tests/e2e-keyboard.mjs` 是 T010 证据脚本，不是 T012 的 §8.4 完整流程；Playwright 仍未安装）。

## 修改文件

```text
M  tests/python/test_api.py          (仅 1 处：见“超出允许清单的一处修改”)
M  web/index.html
M  web/package.json
M  web/src/App.tsx
M  web/src/api/client.ts
M  web/src/styles.css
M  web/vite.config.ts
A  web/src/api/format.ts
A  web/src/api/presets.ts
A  web/src/components/ContinuityPanel.tsx
A  web/src/components/ExportPanel.tsx
A  web/src/components/HypothesisMatrix.tsx
A  web/src/components/InputPanel.tsx
A  web/src/components/TimelineCompare.tsx
A  web/src/components/WitnessPanel.tsx
A  web/src/vite-env.d.ts
A  web/tests/e2e-keyboard.mjs
A  web/tests/ui.test.ts
A  evidence/handoffs/P017-T010/            (本交接包)
```

完整清单见 `changed_files.txt`；逐文件 SHA-256 见 `SHA256SUMS.txt`（实现 / 测试 / 交接文件；`web/dist` 为 gitignored 构建产物，不在清单内）。
未改动：`src_py/**` 全部（Python 核心冻结）、`web/oracle/**`（T003 Oracle）、`tests/fixtures/FS-*.json`（冻结）。

### 超出允许清单的一处修改（必须明说）

T009 的 `tests/python/test_api.py::test_live_static_asset` 把 T001 构建产物的内容哈希文件名写死了（`/assets/index-5zxx7FeA.js`）。`web/dist` 是 gitignored 的构建产物，任何一次 UI 重建都会改变该哈希——T010 重建后测试即失败（`404 != 200`，不是产品问题）。任务同时要求“重建 Vite 产物”和“Python 346 测试仍通过”，两者只有更新这一处写死的文件名才能同时满足，因此本卡只改了这一行（文件名 → 当前构建的 `index-P8cfK4rl.js`，并在测试内加了注释说明原因），测试意图（静态资源 200）未变，未动任何 Python 产品代码与任何其他测试。T012 应将其泛化为从 `dist/index.html` 读取文件名，不再写死哈希。

## 验收命令与真实结果

执行目录 `/home/hatch/workspace/p017-frameshift/`；退出码见 `exit_codes.txt`（全部为 0）。

| # | 命令 | 退出码 | 真实结果 |
|---|---|---|---|
| 1 | `cd web && npm run typecheck && npm run test && npm run build` | 0 | typecheck 通过；vitest **15/15**（smoke 1 + ui 14）；Vite build 成功（38 modules；`dist/assets/index-P8cfK4rl.js` 255.69 kB / `index-DmFhrijv.css` 4.60 kB；stderr 为空） |
| 2 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python` | 0 | `Ran 346 tests — OK` |
| 3 | `node web/tests/e2e-keyboard.mjs evidence/handoffs/P017-T010/screenshots evidence/handoffs/P017-T010/e2e-keyboard.log` | 0 | **20/20 检查通过**；4 张截图已生成；0 外部网络请求 |

关键证据行（命令 1，节选自 `stdout.log`）：

```text
Test Files  2 passed (2)
     Tests  15 passed (15)
vite v7.3.7 building client environment for production...
✓ built in 1.82s
```

关键证据行（命令 3，节选自 `e2e-keyboard.log`）：

```text
PASS  FS-025 analysis returns AMBIGUOUS
PASS  witness boundary A is the exact fraction 86400000/1001
PASS  witness boundary B is the exact fraction 86400/1
PASS  witness delta is the exact fraction 86400/1001
PASS  witness first different picture frame is 86313
PASS  FS-031 continuity classification is LABEL_SKIP_ONLY — got LABEL_SKIP_ONLY
PASS  FS-032 continuity classification is ACTUAL_FRAME_GAP — got ACTUAL_FRAME_GAP
PASS  zero external network requests during the whole E2E run — 10 requests, all 127.0.0.1:8765
E2E summary: 20/20 checks passed
```

## 日志位置

本包内：

- `stdout.log` / `stderr.log`：命令 1 的完整输出（stderr 为空——构建与测试无警告输出）。
- `python-regression-stdout.log` / `python-regression-stderr.log`：命令 2 的完整输出（unittest `-v` 明细在 stderr——这是 unittest 的真实行为，不是日志缺失；此处为非 `-v` 运行，stderr 只有汇总行）。
- `e2e-keyboard.log`：命令 3 的完整输出（20 项检查逐项 PASS/FAIL + 截图记录）。
- `exit_codes.txt`：命令 1–3 的退出码（均为 0，带命令标签）。
- `commands.txt`：命令 1–3 的原文。
- `test_summary.json`：测试计数汇总。
- `SHA256SUMS.txt`：实现 / 测试 / 交接文件的 SHA-256（`result_commit.txt` 除外，见下）。
- `screenshots/`：`fs025-ambiguous-wide.png`（1280×900）、`fs-031-wide.png`、`fs-032-wide.png`、`fs025-ambiguous-narrow.png`（390×844）。

## 已知限制

见 `known_limits.md`（要点：时间线示意条为等宽分段、不按时长比例；导出走 T009 最小 `/api/export`；E2E 用 Space 而不用 Enter 激活按钮——headless-shell 的 CDP Enter 怪癖，见正文；`test_live_static_asset` 仍写死构建哈希，待 T012 泛化；`web/dist` 未入库、gitignored；README 仍写 UI skeleton，未随本卡更新，T014 统一处理；Windows `NOT_TESTED`）。

## 失败回退点

- 回退：`git revert <result commit>` 或 `git reset --hard cc7ee8d`（T009 base commit），即恢复 T009 冻结状态；本卡未创建分支，工作在一个 commit 内（另加一个仅记录 hash 的打包 commit，见下）。
- 回退后 `web/src/**` 恢复为 T001 骨架（App 占位页 + 空 client），`web/dist` 需重新构建（T001 产物哈希 `index-5zxx7FeA.js`，`test_api.py` 的写死文件名也随之恢复）；T009 的 346 个 Python 测试与 40/40 fixtures 不受影响。
- 不得降级：任何回退或修复都不得在 UI 里重写帧算法、不得加视频上传/预览、不得接模型、不得联网（只调 127.0.0.1）。

## 下一任务 T011 的依赖

- T011（JSON 导入 / 导出与 Markdown 报告）可直接使用本卡的 UI 与 API：
  - 本地运行：`PYTHONPATH=src_py python3 -m frameshift serve --host 127.0.0.1 --port 8765`（本 VM 无裸 `python`，用 `python3`；包未安装，必须加 `PYTHONPATH=src_py`）；浏览器打开 `http://127.0.0.1:8765`，静态根目录为 `web/dist`（本卡已重建，`index-P8cfK4rl.js`）。
  - UI 结构：`web/src/App.tsx` + 6 个组件；导出面板 `ExportPanel.tsx` 已接 `/api/export`（JSON/Markdown 下载 + 复制摘要），T011 在此基础上加文件导入（`<input type=file>` 读 JSON）、JSON round-trip 与 hash 保持校验、报告模板扩展。
  - 预设场景：`web/src/api/presets.ts`（7 个，逐字节等同冻结 fixtures 输入）；纯展示 helpers：`web/src/api/format.ts`（含 `parseEditList`、`buildSummary`、`applyDeclaration`）。
  - 键盘 E2E 脚本：`web/tests/e2e-keyboard.mjs`（`node web/tests/e2e-keyboard.mjs <截图目录> [日志文件]`；自启动 Python 服务与 headless Chromium，用完即停，端口 8765/9222 无残留）；T012 的 §8.4 完整流程（导出/重新导入/hash 校验、0 外部请求）可在其上扩展，但注意本卡发现的两点：(a) headless-shell 下 CDP Enter 不激活原生按钮，用 Space；(b) `test_live_static_asset` 写死构建哈希，任何重建后都须同步更新文件名或改为从 `dist/index.html` 读取。
  - T011 验收仍用 `cd web && npm run typecheck && npm run test && npm run build`；全量 Python 回归须保持 346 个测试通过（若重建 `web/dist` 改变 JS 哈希，`test_api.py:536` 的写死文件名须同步更新，直至 T012 将其泛化）。

## 结果 commit 说明

一个文件无法包含其自身所在 commit 的 hash（hash 定点问题：commit hash 由包含该文件的 tree 决定），因此本卡不用 `amend`。实际做法是两个 commit，不做任何 amend（沿用 T005–T009 的做法）：

1. **T010 工作 commit**（消息即任务要求的格式，含真实测试数）：包含全部 UI 实现、测试、E2E 脚本与除 `result_commit.txt` / `changed_files.txt` 外的全部交接包文件。其 hash 即 `result_commit.txt` 所填之值，也是本 HANDOFF 所述“结果 commit”。
2. **打包 commit**（仅新增 `result_commit.txt` 与 `changed_files.txt`，消息 `T010: record result commit hash`）：最终 HEAD；除这两个文件外不改任何内容。

`result_commit.txt` 因此命名的是包含全部 T010 实现与证据的工作 commit（在 `git log` 中可见，是最终 HEAD 的父 commit），而非一个被 amend 替换掉的旧 hash。两个 hash 均记录在 `result_commit.txt` 的注释行与本节，`git log --oneline -3` 可核对。
