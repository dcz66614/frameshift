# FrameShift 帧界镜 (P017)

> AI 剪辑清单的帧级时间语义与漂移取证实验室。
> **状态：`S0 PASS`（T001–T003，2026-11-07：40/40 fixtures，100/100 hash）+ S1 T004–T012 已完成（Python 测试 434+、Vitest 24、Oracle 41、E2E 3、fixtures 40/40、hash 100/100）；T013 独立审查修复（FIX-T013）已完成，待复审。**
> **用户价值状态：`USER_VALUE_NOT_MEASURED`**
> **真人参与者：0（全程零真人）**

权威规格：`PROJECT_BOOK.md v1.0.0` / `IMPLEMENTATION_PLAN.md v1.0.0`
（规格文件不在本仓库内，见 Drive `agent project auto/P017-frameshift/00_spec/`）。

## 这是什么

当 AI 生成的剪辑清单没有说明帧率（23.976 还是 24）、时间码制式（29.97 DF 还是
NDF）、59.94 使用哪种时间码解释、以及出点是最后一帧还是第一帧之外时，
FrameShift 不猜答案，而是枚举所有合法解释，用精确有理数和整数帧计算各解释的
时间线，指出最早分叉的剪辑边界，并给出最短漂移见证。

非目标：不是视频编辑器、播放器、转码器、NLE 插件；不读取真实视频文件；
不解析任意自然语言；不调用任何模型或网络服务。产品运行时完全离线。

## 技术栈（T001 冻结）

| 层 | 技术 | 版本（见 lockfile） |
|---|---|---|
| Python 核心 | Python 3.12+ 标准库（`fractions.Fraction`），运行时零第三方依赖 | Python 3.12.3（本 VM 实测） |
| UI | TypeScript 5.x + React 19.x | 见 `web/package.json` / `web/package-lock.json` |
| 构建 | Vite（T001 实测兼容的稳定版） | 见 `web/package-lock.json` |
| Python 测试 | `unittest`（标准库） | — |
| TS 测试 | Vitest | 见 `web/package-lock.json` |
| E2E | Playwright（T012 接入并实测 3/3） | — |
| Node | 24.x LTS（本 VM 实测 v24.22.1），仅用于构建 / 测试 | Node v24.22.1 |

## 目录结构（项目书 §9.3）

```text
p017-frameshift/
├── pyproject.toml
├── README.md
├── LICENSE                     # Apache-2.0
├── THIRD_PARTY_NOTICES.md
├── src_py/frameshift/          # Python 核心（T002–T012 全部已实现）
│   ├── __init__.py
│   ├── __main__.py             # T009 实现 serve CLI
│   ├── rates.py                # T002
│   ├── timecode.py             # T002
│   ├── intervals.py            # T004
│   ├── continuity.py           # T005
│   ├── hypotheses.py           # T006
│   ├── witness.py              # T007
│   ├── canonical.py            # T008
│   ├── analyze.py              # T008/T009
│   ├── api.py                  # T009
│   └── server.py               # T009
├── web/                        # TypeScript + React 前端
│   ├── package.json
│   ├── package-lock.json
│   ├── tsconfig.json
│   ├── vite.config.ts
│   ├── src/                    # T010 实现
│   ├── oracle/                 # 独立 BigInt Reference Oracle；T003 实现
│   └── tests/                  # Vitest smoke 测试（骨架）
├── tests/
│   ├── python/                 # Python unittest
│   ├── fixtures/               # 40 组合成 fixtures FS-001…FS-040；T003 冻结
│   └── e2e/                    # Playwright E2E；T012 接入
├── scripts/                    # 发布脚本；T014 实现 verify_release.py
└── evidence/
    ├── environment/            # T001 环境证据（environment.md、ADR-T001.md、ADR-T004.md、ADR-T013-R01.md）
    ├── s0/                     # T003 S0 报告
    ├── tests/                  # T012
    ├── offline/                # T012
    ├── performance/            # T012
    ├── screenshots/            # T010/T012
    └── review/                 # T013
```

## 运行与验收（Linux 云 VM；`python` 命令不存在时用 `python3`）

```sh
# 环境版本
python3 --version
node --version
npm --version
git --version

# Python 核心测试（unittest 全量）
python3 -m unittest discover -s tests/python -v

# frameshift CLI（verify-fixtures / repeat-hash / serve）：包未安装，
# 须显式给出包路径（本 VM 无裸 python 命令，用 python3；详见 ADR-T004）
PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle

# 前端：类型检查、测试、构建
cd web
npm ci --offline
npm run typecheck
npm run test
npm run build
```

Windows 说明：本项目目标平台为 Windows 11 优先，但 T001 在 Linux 云 VM 上
执行，**Windows 实测信息为 `NOT_TESTED`**（见 `evidence/environment/environment.md`）。
Windows 上验收命令中的 `python3` 对应 `python`。

## 关键语义（冻结，不可由施工自行更改）

- 精确帧率：23.976 = 24000/1001、24 = 24/1、25 = 25/1、29.97 = 30000/1001、
  59.94 = 60000/1001。内部真值只用整数 / `Fraction`，禁止 float 判定。
- 59.94 按 SMPTE ST 12-1 frame-pair 模式：标签率 30 pair/s，每标签 2 画面帧；
  00–59 full-frame vendor profile 明确拒绝（`UNSUPPORTED_59_94_FULL_FRAME_PROFILE`）。
- DF 只跳过时间码标签，不删除画面帧。
- 未知声明不猜测：枚举合法假设，无法唯一判定时返回 `AMBIGUOUS`。
- 每份清单最多 500 个 segment、最多 14 个合法假设；同一输入 100 次运行
  SHA-256 必须 100/100 一致。

## 阶段状态

- S0（T001–T003）：**PASS**（2026-11-07）。环境、精确时间码核心、独立
  BigInt Oracle、40/40 fixtures、100/100 hash 全部通过；报告见
  `evidence/s0/S0_REPORT.md`。
- S1：T004 区间端点语义、T005 连续性分类、T006 假设枚举、T007 见证、
  T008 规范化与分析、T009 HTTP API、T010 UI、T011 导入/导出、T012 全量
  自动化与性能门禁已全部完成（2026-11-07）；T013 独立审查修复
  （FIX-T013）已完成，待复审。
- S0 硬门见实施计划书 §0.3；任一项不满足即 FAIL / STOP。
