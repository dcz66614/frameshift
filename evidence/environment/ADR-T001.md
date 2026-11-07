# ADR-T001 — T001 工具链决策记录

> 日期：2026-11-07；作者：P017 T001 施工员；状态：已采纳。
> 原则（实施计划书 §1.14）：只调整版本组合并记录 ADR；不得改变产品技术边界。

## ADR-001-1：Linux 验收用 `python3`，规格的 `python` 指 Windows

- 背景：规格验收命令写 `python --version` / `python -m unittest …`（Windows 写法）。
  本 Linux 云 VM 上裸 `python` 不存在（`python --version` 退出码 127），只有
  `/usr/bin/python3`（3.12.3）与 `/usr/bin/python3.12`。
- 决定：T001 及后续 Linux 施工一律用 `python3` 执行 Python 验收，并在 README、
  测试文件注释与 `environment.md` 中写明对应关系；Windows 上对应命令仍为 `python`。
- 未做的事：没有创建 alias / shim / 符号链接去伪装 `python` 命令；没有修改系统环境。
- 影响：无产品影响；仅文档与命令拼写。

## ADR-001-2：Node 24.22.1（当前 LTS）+ npm 10.9.4

- 背景：规格要求 Node 24.x 或已实测兼容的当前 LTS，仅用于构建 / 测试。
- 决定：采用本机已安装的 Node v24.22.1 + npm 10.9.4，不另行安装其他 Node 版本。
- 验证：`npm run typecheck / test / build` 与 `npm ci --offline` 全部退出码 0。

## ADR-001-3：Vite 7.3.7 + React 19.3.1 + TypeScript 5.9.3 + Vitest 4.1.12

- 背景：规格要求 TS 5.x + React 19.x；Vite 用 T001 实测兼容的稳定版本并冻结。
- 决定：解析到当时的最新稳定版并冻结进 `web/package-lock.json`（lockfileVersion 3，
  SHA-256 见 `environment.md` §4.2）：vite 7.3.7、react/react-dom 19.3.1、
  typescript 5.9.3、@vitejs/plugin-react 5.2.0、vitest 4.1.12、
  @types/react(-dom) 19.3.0。
- 验证：typecheck / vitest（1/1）/ build（29 modules，1.55s）全部通过；
  `npm ci --offline` 重装后重建通过。
- 备选：若后续任务在 Windows 上发现 Vite 7 不兼容，可降级到 Vite 6.x + Vitest 3.x
  组合（彼时须另立 ADR，不得静默更换）。

## ADR-001-4：`web/.npmrc` 设置 `legacy-peer-deps=true`

- 背景：首次 `npm install`（严格 peer 解析）失败，npm 10.9.4 arborist 崩溃：
  `TypeError: Cannot read properties of null (reading 'edgesOut')`，
  位置 `build-ideal-tree.js:1289 #loadPeerSet`，发生在解析 vitest 4.1.12 的
  peer 图（`@vitest/browser-playwright` 链）时。属 npm 自身 bug，与依赖选择无关。
- 决定：改用 `npm install --legacy-peer-deps`（一次成功，94 个包，0 vulnerabilities），
  并把 `legacy-peer-deps=true` 写入 `web/.npmrc` 使后续安装确定性复现。
  lockfile 仍完整冻结全部版本；`npm ci` 直接按 lockfile 安装，不受该标志语义影响
  （已验证 `npm ci --offline` 退出码 0）。
- 未做的事：没有降级 vitest / vite 以绕开 bug（最新稳定版组合本身可正常工作，
  只是 npm 解析器有 bug）；没有改动任何产品代码。
- 后续：若升级 npm 后该 bug 消失，可由后续任务移除该标志并验证（另立 ADR）。

## ADR-001-5：`vite.config.ts` 从 `vitest/config` 导入 `defineConfig`

- 背景：从 `vite` 导入 `defineConfig` 时，`test` 字段报
  `TS2769: 'test' does not exist in type 'UserConfigExport'`，typecheck/build 退出码 1。
- 决定：改从 `vitest/config` 导入（其 `defineConfig` 类型包含 test 选项），为
  Vitest 官方标准做法。修复后 typecheck/build 均为 0。
- 影响：仅类型导入；运行时行为不变。

## ADR-001-6：Playwright 与浏览器推迟到 T012

- 背景：本 VM 未安装任何浏览器（chromium/firefox 均无）；T001 验收命令不含浏览器步骤。
- 决定：T001 不安装 Playwright/浏览器；`tests/e2e/` 只留 README 说明；
  T012 再安装并实测记录版本。`web/` 构建产物暂未做浏览器渲染验证。
- 影响：无；E2E 本就属于 T012。

## ADR-001-7：Python 核心用 `src_py/` src-layout + 测试内 `sys.path` 注入

- 背景：Python 核心在 `src_py/frameshift/`（项目书 §9.3）；验收命令
  `python -m unittest discover -s tests/python -v` 从项目根执行，不经过安装步骤。
- 决定：`pyproject.toml` 用 setuptools `package-dir = {"" = "src_py"}` 声明布局；
  测试模块在导入 `frameshift` 前把 `src_py` 插到 `sys.path` 前端
  （见 `tests/python/test_skeleton.py` 注释；T002+ 测试沿用同一约定）。
  不设 `PYTHONPATH` 环境依赖，不写 `sitecustomize` hack。
- 影响：`pip install -e .` 同样可用（同一布局声明）；运行期仍为标准库零依赖。
