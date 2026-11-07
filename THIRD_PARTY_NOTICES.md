# THIRD_PARTY_NOTICES.md — FrameShift (P017)

> 初版：T001（2026-11-07）。项目许可：Apache-2.0（见 `LICENSE`，项目书 §11 建议）。
> 本文件由 T013 复核、T014 随发布包冻结。以下版本取自 T013 实测安装
> （`web/package-lock.json`，lockfileVersion 3，151 个包条目——`packages`
> 对象条目数，含根条目；其中 150 个为 `node_modules/` 下具名包）。

## 1. Python 运行时：零第三方依赖

Python 核心只用标准库（`fractions`、`http.server`、`hashlib`、`json`、
`unittest` 等）。`pyproject.toml` 中 `dependencies = []`。
运行时无第三方 Python 包需要声明。

## 2. Web 构建 / 开发依赖（直接依赖）

| 包 | 版本（已冻结） | 许可证 | 用途 |
|---|---|---|---|
| react | 19.3.1 | MIT | UI |
| react-dom | 19.3.1 | MIT | UI |
| typescript | 5.9.3 | Apache-2.0 | 类型检查与构建 |
| vite | 7.3.7 | MIT | 前端构建 |
| @vitejs/plugin-react | 5.2.0 | MIT | Vite React 插件 |
| vitest | 4.1.12 | MIT | TS 测试 |
| @types/react | 19.3.0 | MIT | 类型声明 |
| @types/react-dom | 19.3.0 | MIT | 类型声明 |
| @playwright/test | 1.65.0 | Apache-2.0 | E2E 测试（T012 接入） |
| @types/node | 24.19.2 | MIT | 类型声明（Oracle CLI 构建用；T012 接入） |

## 3. 主要传递依赖（Vite / Vitest 内部）

| 包 | 版本（已冻结） | 许可证 | 说明 |
|---|---|---|---|
| esbuild | 0.28.2 | MIT | Vite 打包器（含 `@esbuild/linux-x64` 0.28.2 平台包） |
| rollup | 4.68.0 | MIT | Vite 打包器 |
| playwright | 1.65.0 | Apache-2.0 | `@playwright/test` 的运行器依赖（T012 接入） |
| playwright-core | 1.65.0 | Apache-2.0 | Playwright 核心（T012 接入） |

完整传递依赖清单以 `web/package-lock.json` 为准（T001 时 0 vulnerabilities，
`npm install` / `npm ci --offline` 报告）。

## 4. 尚未引入的依赖（后续任务）

- 无。计划内第三方依赖已全部引入（Playwright E2E 与 @types/node 均于
  T012 接入，见 §2–§3）。任何新增依赖必须先记入本文件并核对许可证，
  不得在发布时才补记。

## 5. 参考资料（非依赖）

项目书 §14 所列参考（SMPTE ST 12-1、Microsoft 精确帧率表、OTIO、
`eoyilmaz/timecode`、`opencinemac/vtc-py`、`timecode.js`、PySceneDetect
Issue #593、SMPTE EG 40）仅为设计参考，不复制其源码，不构成依赖；
T002 不得复制第三方时间码库（实施计划书 T002 禁止修改项）。
