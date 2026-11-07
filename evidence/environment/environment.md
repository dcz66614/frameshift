# P017 FrameShift — 环境证据（T001）

> 探测时间：2026-11-07 14:29–14:33 UTC（VM 本地时间 = UTC）
> 探测主机：`htch-runtime`（Linux 云 VM，非 Sam 的 Windows PC）
> 结论：骨架可复现；Windows 部分如实标记 `NOT_TESTED`，未编造任何 Windows 实测结果。
> 用户价值状态：`USER_VALUE_NOT_MEASURED`；真人参与者：0。

## 1. 操作系统与硬件

| 项 | 实测值 |
|---|---|
| OS | Ubuntu 24.04.5 LTS (Noble Numbat) |
| 内核 | Linux 7.0.0-43-generic x86_64 |
| 镜像 | hatch-image 0.1.46 |
| CPU | AMD EPYC 9D25（宿主机 126 核；本 VM 可见 4 vCPU） |
| 内存 | 7.7 GiB 总计（探测时可用约 365 MiB，见下） |
| 磁盘 | /home/hatch 150G，总用 12G，可用 139G（8%） |
| 主机名 | htch-runtime |
| 时区 | UTC（`TZ` 未设置；本地时间 = UTC） |
| Locale | LANG 未设置；LC_CTYPE=POSIX |
| 运行时长 | 探测时 uptime 1:59（VM 曾重启，见说明） |

原始输出（`uname -a` / `free -h` / `df -h`）：

```text
Linux htch-runtime 7.0.0-43-generic #1 SMP PREEMPT_DYNAMIC Fri Oct 23 11:56:57 UTC 2026 x86_64 GNU/Linux
Mem: 7.7Gi total, 7.4Gi used, 201Mi free, 365Mi available; Swap 1.0Gi (439Mi used)
Filesystem /dev/mapper/rv 150G 12G 139G 8% /home/hatch
```

## 2. 语言与工具链（验收命令真实结果）

| 命令 | 结果 | 退出码 |
|---|---|---|
| `python3 --version` | Python 3.12.3 | 0 |
| `python --version` | `python: command not found`（本 VM 无裸 `python` 命令） | 127 |
| `node --version` | v24.22.1 | 0 |
| `npm --version` | 10.9.4 | 0 |
| `git --version` | git version 2.43.0 | 0 |

补充实测：

- Python 解释器：`/usr/bin/python3`（3.12.3）；`/usr/bin/python3.12` 同版本；
  `/usr/local/bin/` 下无任何 python。pip：`pip 24.0`（`/usr/lib/python3/dist-packages/pip`）。
- Python 标准库冒烟：`fractions.Fraction(24000, 1001)` 正常（T002 的主算法运行时）。
- Node 内部版本：V8 13.6.233.17-node.58，OpenSSL 3.5.9，ICU 78.3，npm registry `https://registry.npmjs.org/`。
- Git：本机无 `~/.gitconfig`（`git config --global --list` 报错 "No such file"）；
  T001 之前工作目录不是 git 仓库；T001 在工作目录内新建本地仓库并提交（见 §7），
  未配置任何 remote，未向 Drive/GitHub 上传任何东西。

### 2.1 `python` vs `python3`（重要）

规格验收命令写的是 `python --version` / `python -m unittest …`（Windows 写法）。
本 Linux VM 上裸 `python` 不存在（退出码 127），等价命令是 `python3`。
T001 的全部 Python 验收均以 `python3` 执行，并在 README / 测试注释中写明；
Windows 上对应命令仍为 `python`。详见 `ADR-T001.md`。

### 2.2 `python -m frameshift …` 在本 VM 上的实际跑法（T004 补记）

规格验收命令写的是 `python -m frameshift verify-fixtures` /
`repeat-hash` / `serve`（Windows 写法）。本 VM 上除 §2.1 的 `python` →
`python3` 差异外，还有第二个原因：`frameshift` 包没有安装（`src_py/`
src-layout，只声明了 `package-dir`，从未执行 `pip install`），所以
`python3 -m frameshift …` 会报 `ModuleNotFoundError`。单元测试不受影响
（各测试模块按 T001 约定自行注入 `sys.path`）；CLI 命令必须显式给出包路径：

```sh
PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle
PYTHONPATH=src_py python3 -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100
```

T004 实测：`verify-fixtures` 40/40 通过（退出码 0）。详见 `ADR-T004.md`
（ADR-004-1）。Windows 上对应命令仍为 `python -m …`（Windows 侧是否需要
`PYTHONPATH` / 安装步骤，待 Windows 实测时再记录，当前为 `NOT_TESTED`）。

## 3. 浏览器

**本 VM 未安装任何浏览器。** `which chromium chromium-browser google-chrome
google-chrome-stable firefox` 全部无结果；`/usr/bin` 下无 chrom*/firefox 可执行文件。

影响：

- Playwright E2E（T012，实施计划书 §8.4）无法在 T001 执行；Playwright 与浏览器
  安装推迟到 T012，届时再实测并记录版本。
- `npm run build` 产物仅做静态构建验证，未做浏览器渲染验证（T010/T012 补）。
- 本项不是 T001 的失败：T001 验收命令不含浏览器步骤。

## 4. 依赖版本（已冻结）

### 4.1 Python 运行时：零第三方依赖

`pyproject.toml`：`requires-python = ">=3.12"`，`dependencies = []`。
核心只用标准库（`fractions`、`http.server`、`hashlib`、`json`、`unittest` 等）。
无 requirements 文件，无虚拟环境（骨架测试直接用系统 Python 3.12.3）。

`pyproject.toml` SHA-256：`4837fb2dfe7b6dc723f91a0b9bf12235e62dc080d2048675b6296e1fe31d95bc`

### 4.2 Web 构建依赖（`web/package-lock.json`，lockfileVersion 3）

| 包 | 解析版本 | 用途 | 许可证 |
|---|---|---|---|
| vite | 7.3.7 | 前端构建（T001 实测兼容的稳定版） | MIT |
| react | 19.3.1 | UI | MIT |
| react-dom | 19.3.1 | UI | MIT |
| typescript | 5.9.3 | 类型检查 | Apache-2.0 |
| @vitejs/plugin-react | 5.2.0 | Vite React 插件 | MIT |
| vitest | 4.1.12 | TS 测试 | MIT |
| @types/react | 19.3.0 | 类型声明 | MIT |
| @types/react-dom | 19.3.0 | 类型声明 | MIT |
| esbuild | 0.28.2 | Vite 内部打包（传递依赖） | MIT |
| rollup | 4.68.0 | Vite 内部打包（传递依赖） | MIT |

- lockfile 共 146 个包条目，94 个实际安装包；`npm ci --offline` 验证通过；
  `npm install` 报告 0 vulnerabilities。
- `web/package-lock.json` SHA-256：`73bc7b3f4c4ace568a27fc347ca2f7cec1722f25a3275a73fb3266fdc7d020fb`
  （74,235 字节；2026-11-07 14:32 生成）
- 全部许可证另见 `THIRD_PARTY_NOTICES.md`（T013 复核）。

## 5. 验收命令真实结果（T001）

执行目录：`/home/hatch/workspace/p017-frameshift/`（`web/` 命令除外，见标注）。

| # | 命令 | 退出码 | 关键日志行 |
|---|---|---|---|
| 1 | `python3 --version` | 0 | `Python 3.12.3` |
| 2 | `python --version` | 127 | `python: command not found` |
| 3 | `node --version` | 0 | `v24.22.1` |
| 4 | `npm --version` | 0 | `10.9.4` |
| 5 | `git --version` | 0 | `git version 2.43.0` |
| 6 | `python3 -m unittest discover -s tests/python -v` | 0 | `Ran 3 tests in 0.000s — OK`（test_package_imports / test_user_value_status_frozen / test_version_is_t001_skeleton） |
| 7 | `cd web && npm run typecheck` | 0 | `tsc -b --noEmit` 无错误输出 |
| 8 | `cd web && npm run test` | 0 | `Test Files 1 passed (1); Tests 1 passed (1)`（vitest 4.1.12，smoke.test.ts） |
| 9 | `cd web && npm run build` | 0 | `✓ built in 1.55s`；29 modules；`dist/index.html 0.43 kB`；`dist/assets/index-5zxx7FeA.js 223.05 kB` |
| 10 | `cd web && npm ci --offline`（删 node_modules 后） | 0 | `added 94 packages`；`found 0 vulnerabilities`；随后重建 `✓ built in 1.79s` |

注意：命令 7/9 在修复 `vite.config.ts` 的 `defineConfig` 导入（见 §6.2）
之前各失败过一次（退出码 1），修复后重跑全部通过。失败与修复过程如实记录，
不掩盖。

## 6. 遇到的问题与处理（只调整版本组合，均已记录 ADR）

### 6.1 npm 10.9.4 arborist 崩溃（已解决，不改产品边界）

首次 `npm install` 失败：

```text
npm error Cannot read properties of null (reading 'edgesOut')
TypeError at #loadPeerSet (.../arborist/lib/arborist/build-ideal-tree.js:1289:38)
```

根因：npm 10.9.4 的 arborist 在解析 vitest 4.1.12 的 peer 依赖图
（`@vitest/browser-playwright` 链）时崩溃，属 npm 自身 bug，与本项目依赖选择无关。
处理：改用 `npm install --legacy-peer-deps`，一次成功；并把
`legacy-peer-deps=true` 写入 `web/.npmrc`，使后续安装确定性复现。
`npm ci --offline` 不受此影响（直接按 lockfile 安装，已验证通过）。
详见 `ADR-T001.md`。

### 6.2 `vite.config.ts` 类型错误（已解决）

`defineConfig` 从 `vite` 导入时，`test` 字段报
`TS2769: 'test' does not exist in type 'UserConfigExport'`，导致 typecheck/build
退出码 1。处理：改从 `vitest/config` 导入 `defineConfig`（其类型包含 test 选项），
标准做法；修复后 typecheck/build 均为 0。

### 6.3 无 `python` 命令（已记录，未“修复”）

本 VM 只有 `python3`。未创建 alias/shim 去伪装 `python`；验收以 `python3`
执行并在文档中写明对应关系。详见 `ADR-T001.md`。

## 7. 工作区版本控制（本地）

T001 在工作目录内新建本地 git 仓库并提交骨架（base commit，供 T002 引用）：

- 仓库：`/home/hatch/workspace/p017-frameshift/.git`（本地，无 remote）
- 提交信息：`T001: S0 environment probe + engineering skeleton`
- commit：`639ae07042ec7e8484a4d378d740ee1563058c5a`
  （短 hash `639ae07`，`git rev-parse HEAD` 实测，2026-11-07 14:34 UTC）
- 说明：首个提交误含 `web/tsconfig.tsbuildinfo`（`tsc -b` 构建产物），收尾时已将其
  移出版本控制、加入 `.gitignore` 并 amend 为上述 commit；`git status` 干净。

> （提交后补记）commit：PENDING — 由 T001 收尾步骤写入。

未向 Drive、GitHub 或任何外部服务上传任何文件；未对外发送任何消息。

## 8. Windows 实测信息

**`NOT_TESTED`。** 本机是 Linux 云 VM；Windows 11 为目标平台优先，但 T001
未在任何 Windows 机器上执行过以下任何一项：

- `python --version` / `python -m unittest discover -s tests/python -v`；
- `node` / `npm` 版本与 `npm ci`；
- Vite 构建产物在 Windows 浏览器中的渲染；
- `python -m frameshift serve`（T009 才实现）。

Windows 适配与实测留待后续任务在有 Windows 环境时进行；在此之前任何
Windows 相关表述均为目标而非实测结果。目标平台差异风险登记为 P2
（项目书 §12：Windows 兼容差异）。

## 9. 未完成 / 待后续任务

- T002、T003：**已完成**（S0 PASS，2026-11-07；`rates.py` / `timecode.py`、
  独立 TS BigInt Oracle、40 fixtures FS-001…FS-040、100 次 hash；报告见
  `evidence/s0/S0_REPORT.md`）。
- T004：**已完成**（S1 区间端点语义，2026-11-07；`intervals.py`、
  10 个端点 fixtures IV-001…IV-010、28 个新测试、Oracle 交叉核对 10/10；
  交接包见 `evidence/handoffs/P017-T004/`）。
- T005：连续性与帧缺失分类（下一张卡）。
- T009：`serve` CLI 与本地 API（`__main__.py` 目前为占位，退出码 2）。
- T010：真实 React UI（目前为占位 App）。
- T012：Playwright + 浏览器安装与 E2E、离线、性能证据。
- T013：第三方许可证复核（`THIRD_PARTY_NOTICES.md` 初版已建）。
- 运行时网络请求 0 / 真实视频文件读取 0：T001 无运行时服务可测，留待 T012 以
  Playwright route interception + 文件访问审计取证。
