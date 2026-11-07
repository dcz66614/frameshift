# P017-T012 交接包 — S4 全量自动化、离线与性能门禁

> 任务：T012 全量自动化、离线与性能门禁（实施计划 §2 S4、T012 卡片、§8.3 变异测试、§8.4 E2E；项目书 §9.4、§10、§10.1）
> Base commit：`8070fb1`（T011，`git log` 实测 `8070fb162a09153d7f1b5224d76d46bcf186e4ee`）
> 结果 commit：见 `result_commit.txt`（T012 工作 commit；另见末尾“结果 commit 说明”）
> 日期：2026-11-07；施工员：T012（全新会话）；S4 唯一一张卡。

## 完成项

- [x] **1. 泛化 `tests/python/test_api.py::test_live_static_asset`**：不再写死任何构建哈希文件名。测试现从 `web/dist/index.html` 用正则提取全部 `/assets/...` 引用（JS + CSS），逐个向 live server 发 GET 并断言 200 与非空 body；`dist/index.html` 缺失或无 asset 引用时明确失败（提示先 `npm run build`）。历史写死名（T009 `index-5zxx7FeA.js` → T010 `index-P8cfK4rl.js` → T011 `index-DhH0P9eq.js`）只保留在注释的历史说明里，不再参与断言。`test_api.py` 57/57 通过；重建后哈希未变（UI 源码无改动，仍为 `index-DhH0P9eq.js`），泛化逻辑本身已由“从 index.html 读取”这一代码路径验证。
- [x] **2. 变异测试（§8.3，15 项全部覆盖）**：新增 `tests/python/test_mutations.py`，36 个测试方法，每项变异单独命名一个测试类、钉住一个会随变异而失败的精确区分值（整数 / `Fraction`，无十进制真值）。15/15 有测试覆盖，0 项伪造、0 项缺失（详见下表“§8.3 变异覆盖表”）。变异套件 36/36 通过；全量 Python 回归 **434/434**（T011 的 398 个仍通过 + 本卡 36 个）。
- [x] **3. §8.4 E2E 10 步全流程**：新增 `web/tests/e2e/full-flow.e2e.ts`，一个测试跑完 10 步（打开首页、载入 FS-025、确认 AMBIGUOUS 与候选数量 7、选两个假设、看最短见证、FS-031 见 LABEL_SKIP_ONLY、FS-032 见 ACTUAL_FRAME_GAP、导出 JSON/Markdown、重新导入验证 hash、拦截外部网络请求断言 0）。`npm run test:e2e` 共 **3 passed**（export 2 个 + full-flow 1 个）。中途修过一次本卡测试自身的断言错误（见“过程记录”）：timeline 标签实际是 `24（24/1） | NDF | 半开`（含精确分数后缀），不是我最初写的 `24 | NDF | 半开`——产品行为正确，是测试期望写错，已修正。
- [x] **性能计时（T007/T008 未计时，本卡补上）**：新增 `evidence/handoffs/P017-T012/bench-performance.py`，结果写入 `evidence/performance/performance.csv`（61 行数据）与 `performance.md`。40 fixtures P50 0.158 ms / **P95 0.474 ms**（目标 ≤ 250 ms）；500 段 × 14 假设 21 次运行均值 231.538 ms / P50 225.951 ms / **P95 261.704 ms** / max 297.476 ms（目标 ≤ 2 s）。两项目标均 PASS，余量分别为约 500 倍与约 7.6 倍。注意：两次运行的 stress P95 有波动（首次 297.116 ms，落盘的第二次 261.704 ms），属本 VM 负载波动，不影响结论。
- [x] **离线证据**：E2E 全程外部网络请求数为 **0**（full-flow 测试拦截全部 12 个请求，均为 `http://127.0.0.1:8765`；清单落盘为 `evidence/offline/e2e-network-requests.json`，含 8 个 distinct URL：`/`、`/api/health`、`/api/rates`、`/api/analyze`、`/api/export`、`/api/export?format=markdown`、两个 `/assets/` 构建产物）。另新增 `evidence/handoffs/P017-T012/audit-file-access.py`（`sys.addaudithook` 运行时审计 + 源码静态扫描）：对 40 fixtures 各做一次 `analyze()`，期间共打开 40 个 distinct 路径——恰好是 40 个 fixture JSON，**视频文件 0 个**、项目树/stdlib 之外的路径 0 个、源码中视频扩展名命中 0 个；报告见 `evidence/offline/file-access-audit.json`， verdict PASS。审计脚本本身修过两处 API 用法错误（`addauditor` → `addaudithook`；`removeaudithook` 不存在，改为不移除——一次性进程），见“过程记录”。
- [x] **S0 回归未动**：`verify-fixtures` 40/40、`repeat-hash` 100/100 同一哈希 `71c1c95f…`（与 S0 相同）；TS Oracle vitest 41/41（额外跑的，不在验收命令内）。
- [x] **证据目录**：`evidence/tests/`（全量 unittest / vitest / E2E / verify-fixtures / repeat-hash 日志副本）、`evidence/offline/`（E2E 网络拦截清单 + 文件访问审计 JSON）、`evidence/performance/`（性能 CSV + 总结 MD）。本交接包内另有全部命令的完整 stdout/stderr 日志。
- [x] 验收命令全部亲自跑并记录（见下表与日志文件）；无后台进程残留（8765 端口已空，冒烟服务均由 Playwright webServer 自启自停）。

## 未完成项

- 无。T012 卡片的三件具体事（泛化静态资源测试、15 项变异、§8.4 10 步 E2E + 性能计时）与完成定义（全部自动化门槛通过；P0/P1 为 0；USER_VALUE_NOT_MEASURED 保留）均已达成。
- 不属本卡：T013 独立 AI 代码审查与修复、T014 发布冻结与证据归档；Windows `NOT_TESTED`（本 VM 为 Linux，见 known_limits.md）。

## 修改文件

```text
M  tests/python/test_api.py          (仅 test_live_static_asset 泛化 + import re；无产品代码改动)
A  tests/python/test_mutations.py    (§8.3 15 项变异，36 个测试)
A  web/tests/e2e/full-flow.e2e.ts   (§8.4 10 步全流程 E2E)
A  evidence/handoffs/P017-T012/bench-performance.py   (性能基准脚本)
A  evidence/handoffs/P017-T012/audit-file-access.py   (文件访问审计脚本)
A  evidence/tests/*.log              (全量测试日志副本，见下)
A  evidence/offline/e2e-network-requests.json  (E2E 网络拦截清单，测试自动写出)
A  evidence/offline/file-access-audit.json      (文件访问审计报告)
A  evidence/performance/performance.csv / performance.md
A  evidence/handoffs/P017-T012/            (本交接包)
```

完整清单见 `changed_files.txt`；逐文件 SHA-256 见 `SHA256SUMS.txt`（实现 / 测试 / 证据 / 交接文件；`web/dist` 为 gitignored 构建产物、`web/test-results/` 已 gitignore，均不在清单内）。
未改动：`src_py/frameshift/` 全部核心模块（rates、timecode、intervals、continuity、hypotheses、witness、canonical、analyze、api、server、io、`__main__`）、`web/oracle/**`、`web/src/**`、`tests/fixtures/FS-*.json`（冻结）、`web/package.json` / `package-lock.json`（无新依赖）、`pyproject.toml`。

## 验收命令与真实结果

执行目录 `/home/hatch/workspace/p017-frameshift/`（web 命令在 `web/` 内）；退出码见 `exit_codes.txt`（全部为 0）。

| # | 命令 | 退出码 | 真实结果 |
|---|---|---|---|
| 1 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` | 0 | `Ran 434 tests — OK`（T011 的 398 + 本卡变异 36） |
| 2 | `cd web && npm run typecheck && npm run test && npm run build && npm run test:e2e` | 0 | typecheck 通过；vitest **24/24**；Vite build 成功（38 modules；`dist/assets/index-DhH0P9eq.js` 258.35 kB / `index-DmFhrijv.css` 4.60 kB，与 T011 产物哈希相同，因 UI 源码无改动）；Playwright **3 passed**（export 2 + full-flow 1） |
| 3 | `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` | 0 | `verify-fixtures: 40/40 fixtures pass` |
| 4 | `PYTHONPATH=src_py python3 -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100` | 0 | `repeat-hash: 100/100 identical`，`sha256=71c1c95f…`（与 S0 相同） |
| 5 | `PYTHONPATH=src_py python3 evidence/handoffs/P017-T012/bench-performance.py` | 0 | fixtures P95 **0.474 ms**（≤ 250 ms）；500 段 × 14 假设 P95 **261.704 ms**（≤ 2000 ms） |
| 6 | `PYTHONPATH=src_py python3 evidence/handoffs/P017-T012/audit-file-access.py` | 0 | 40 distinct 路径（全为 fixture JSON）；视频文件 **0**； verdict PASS |
| 7 | （额外）`cd web && npm run test:oracle` | 0 | TS Oracle vitest **41/41** |

关键证据行（命令 2，节选自 `e2e-stdout.log`）：

```text
✓  1 tests/e2e/export.e2e.ts:34:3 › export › export JSON/Markdown/scenario, re-import and verify the hash (1.6s)
✓  2 tests/e2e/export.e2e.ts:143:3 › export › export invalid file import is rejected with a message (515ms)
✓  3 tests/e2e/full-flow.e2e.ts:55:3 › full-flow › §8.4 ten steps: FS-025 AMBIGUOUS, witness, FS-031/032 continuity, export, re-import, zero external requests (1.3s)

  3 passed (5.2s)
```

关键证据行（命令 5，节选自 `bench-stdout.log`）：

```text
- P95: 0.474 ms (target <= 250 ms: PASS)
- P95: 261.704 ms (target <= 2000 ms: PASS)
```

## §8.3 变异覆盖表（15/15）

每行：变异 → 区分值（变异下会失败的断言）→ 本卡新测试 → 既有测试佐证（无一伪造；新测试均亲自跑过，36/36）。

| # | 变异 | 区分值 | 本卡测试 | 既有佐证 |
|---|---|---|---|---|
| 1 | 23.976 当 24/1 | 86400 帧 = Fraction(18018,5) s；目标坐标差 86400/1001 | `TestMutant01…` 3 个 | test_timecode 一小时分歧、FS-008 |
| 2 | 29.97 当 30/1 | 30 帧 = Fraction(1001,1000) s；1h NDF 108000 / DF 107892 | `TestMutant02…` 3 个 | test_timecode 1 秒、FS-004/009/010 |
| 3 | 59.94 pair 当 60 labels/s | nominal_label_rate 30；1s = 30 labels = 60 帧；1h DF 215784 | `TestMutant03…` 3 个 | test_5994_is_frame_pair_not_60_labels、FS-006/007/011 |
| 4 | pictures_per_label 错为 1 | 1 label = 2 帧；CLOSED 单 label = 4 帧 | `TestMutant04…` 2 个 | test_api rates 载荷、FS-006 |
| 5 | DF 每分钟都 drop | 1h DF 跳 108 labels（非 120）→ 107892 帧；59.94 跳 216 pair labels → 215784 | `TestMutant05…` 2 个 | FS-010、test_timecode DF 一小时 |
| 6 | 十分钟边界仍 drop | 00:10:00;00 合法且索引恰为 17982；00:01:00;00 非法 | `TestMutant06…` 2 个 | FS-014 / FS-016 |
| 7 | DF skip 当丢帧 | FS-031 LABEL_SKIP_ONLY 缺 0 帧；FS-032 ACTUAL_FRAME_GAP 缺 1 帧 | `TestMutant07…` 2 个 | test_canonical FS-031/033、连续性套件 |
| 8 | CLOSED 漏 +1 | [100,150] = 51 单位；59.94 pair = 102 帧；单地址 = 1 | `TestMutant08…` 3 个 | FS-020 / FS-022、test_intervals |
| 9 | HALF_OPEN 错加 +1 | [100,150) = 50 单位；59.94 pair = 100 帧；零长拒绝 | `TestMutant09…` 3 个 | FS-021 / FS-023、test_intervals |
| 10 | UNKNOWN 被改常见值 | 全未知 = 恰 14 假设 + AMBIGUOUS；含 DF 与两种端点；无非法组合 | `TestMutant10…` 2 个 | test_all_unknown_yields_fourteen、FS-025/026/027 |
| 11 | float 算长序列 | 500 段累计 = 精确 "1001/2" s 与 "12012/1" 帧；canonicalize 拒 float | `TestMutant11…` 2 个 | no-float 源码扫描、test_witness |
| 12 | Fraction 转四舍五入十进制 | 见证边界 "86400000/1001" 等保持 `数字/数字`；FS-029 全部时长/边界无小数点 | `TestMutant12…` 2 个 | test_fs029_off_grid_exact_fraction_not_rounded |
| 13 | BFS 选较长 witness | 两段文档见证前缀 = 1（非 2）；FS-028 诚实前缀 = 2（第一段一致） | `TestMutant13…` 2 个 | test_shortest_prefix_beats_later_pair、FS-028 |
| 14 | hash 混 timestamp | 核心源码无 clock/random 调用；同一输入两次哈希相同；输出无时间戳/run-id 字段 | `TestMutant14…` 3 个 | test_deterministic、repeat-hash 100 |
| 15 | 59.94 full-frame 被静默接受 | FF=59 抛错；FS-039 = INVALID_INPUT + UNSUPPORTED_59_94_FULL_FRAME_PROFILE | `TestMutant15…` 2 个 | FS-039、test_59_94_full_frame_label_is_invalid_input |

## §8.4 E2E 覆盖表（10/10）

| 步 | §8.4 步骤 | 覆盖位置 | 断言要点 |
|---|---|---|---|
| 1 | 打开首页 | full-flow.e2e.ts | status-bar 可见；status-offline 含“离线” |
| 2 | 载入 FS-025 | full-flow.e2e.ts | preset-FS-025 → 分析 |
| 3 | 确认 AMBIGUOUS 与候选数量 | full-flow.e2e.ts | status-banner AMBIGUOUS；hypothesis-count 含“7 个”；run_hash 格式 |
| 4 | 选两个假设 | full-flow.e2e.ts | 依次点 `hypothesis-24/1\|NDF\|HALF_OPEN` 与 `hypothesis-24000/1001\|NDF\|HALF_OPEN`；timeline-hypothesis 分别显示 `24（24/1） \| NDF \| 半开` 与 `23.976（24000/1001） \| NDF \| 半开`；aria-pressed true |
| 5 | 看最短见证 | full-flow.e2e.ts | witness-panel 可见；前缀“前 1 个剪辑段”；C001；边界 86400000/1001 与 86400/1；差值 86400/1001；首帧 86313 |
| 6 | FS-031 见 LABEL_SKIP_ONLY | full-flow.e2e.ts | preset-FS-031 → UNAMBIGUOUS_WITHIN_MODEL；continuity-A001 = LABEL_SKIP_ONLY |
| 7 | FS-032 见 ACTUAL_FRAME_GAP | full-flow.e2e.ts | preset-FS-032 → continuity-A001 = ACTUAL_FRAME_GAP；hash 与 FS-025 不同 |
| 8 | 导出 JSON/Markdown | full-flow.e2e.ts（export.e2e.ts 另有更细的 3 种导出核对） | FS-032.analysis.json 的 run_hash 一致；FS-032.report.md 含 ACTUAL_FRAME_GAP、hash、USER_VALUE_NOT_MEASURED、`## 最短漂移见证`、`## 各假设结果` |
| 9 | 重新导入验证 hash | full-flow.e2e.ts（export.e2e.ts 另有 FS-025 同款） | 导出场景 JSON 经文件输入重导入 → 重分析 → 同一 run_hash；HTTP 层重分析同一场景亦同一哈希 |
| 10 | 拦截外部网络请求断言 0 | full-flow.e2e.ts + `evidence/offline/e2e-network-requests.json` | 全程 12 个请求全部 `http://127.0.0.1:8765`；external = [] |

## 性能数据

| 场景 | 样本 | P50 | P95 | max | 目标 | 结论 |
|---|---|---|---|---|---|---|
| 40 fixtures 各 1 次 analyze() | 40 | 0.158 ms | **0.474 ms** | 1.702 ms | ≤ 250 ms | PASS |
| 500 段 × 14 假设 analyze() | 21（另 1 次 warm-up 不计） | 225.951 ms | **261.704 ms** | 297.476 ms | ≤ 2 s | PASS（均值 231.538 ms） |

原始逐次数据：`evidence/performance/performance.csv`（61 行）。测量方式：进程内 `time.perf_counter()` 包裹 `frameshift.analyze()`，本 VM CPython，无网络、无模型调用。首次运行 stress P95 为 297.116 ms，落盘的第二次为 261.704 ms，波动来自本 VM 负载，不影响结论（目标 2000 ms）。

## 日志位置

本包内：

- `stdout.log` / `stderr.log`：命令 1 的完整输出（全量 Python unittest `-v` 明细在 stderr——这是 unittest 的真实行为，不是日志缺失）。
- `web-typecheck-stdout.log` / `web-typecheck-stderr.log`：命令 2 的 typecheck 部分。
- `web-test-stdout.log` / `web-test-stderr.log`：命令 2 的 vitest 部分（24/24）。
- `web-build-stdout.log` / `web-build-stderr.log`：命令 2 的 build 部分。
- `e2e-stdout.log` / `e2e-stderr.log`：命令 2 的 Playwright 部分（3 passed）。
- `oracle-stdout.log` / `oracle-stderr.log`：命令 7（额外）的 TS Oracle vitest（41/41）。
- `verify-fixtures.log` / `verify-fixtures.stderr.log`：命令 3 的输出。
- `repeat-hash.log` / `repeat-hash.stderr.log`：命令 4 的输出。
- `bench-stdout.log` / `bench-stderr.log`：命令 5 的输出（性能基准）。
- `audit-stdout.log` / `audit-stderr.log`：命令 6 的输出（文件访问审计）。
- `exit_codes.txt`：七个命令的退出码（均为 0，带命令标签）。
- `commands.txt`：七个命令的原文。
- `test_summary.json`：测试计数汇总。
- `SHA256SUMS.txt`：实现 / 测试 / 证据 / 交接文件的 SHA-256（`result_commit.txt` 除外，见下）。
- `bench-performance.py` / `audit-file-access.py`：命令 5 / 6 的可复跑脚本。
- `evidence/tests/`、`evidence/offline/`、`evidence/performance/`：任务要求的三处输出目录（测试日志副本、离线证据、性能证据）。

## 已知限制

见 `known_limits.md`（要点：Windows NOT_TESTED；性能数字是本 VM 单次测量、两次运行间 stress P95 波动约 35 ms；文件访问审计只覆盖 `analyze()` 的 40 fixtures 运行，不覆盖浏览器端——浏览器端离线性由 E2E 请求拦截覆盖；E2E 依赖本机缓存 Chromium；`test_live_static_asset` 泛化后仍要求先 build；USER_VALUE_NOT_MEASURED 保留；真人参与者 0）。

## 失败回退点

- 回退：`git revert <result commit>` 或 `git reset --hard 8070fb1`（T011 base commit），即恢复 T011 冻结状态；本卡未创建分支，工作在一个 commit 内（另加一个仅记录 hash 的打包 commit，见下）。
- 回退后 `test_mutations.py`、`full-flow.e2e.ts`、两份证据脚本与三处证据目录消失，`test_api.py::test_live_static_asset` 恢复为写死 `index-DhH0P9eq.js` 的版本；T011 的 398 个 Python 测试、40/40 fixtures、100/100 hash 不受影响。
- 不得降级：任何回退或修复都不得改 core 算法、不得读媒体文件、不得放宽 loopback、不得用 float 作真值、不得联网、不得删最短见证。

## 过程记录（诚实记下的两次中途错误，均已修正且未掩盖）

1. 变异套件初版 35/36：`TestMutant12` 误断言 FS-029 状态为 AMBIGUOUS，实际为 UNAMBIGUOUS_WITHIN_MODEL（FS-029 只有一个合法假设）。修正断言为实际状态后 36/36。产品行为正确，是我对 fixture 的假设错了。
2. E2E 初版 2 passed / 1 failed：`timeline-hypothesis` 的实际文本是 `24（24/1） | NDF | 半开`（`hypothesisLabel` 会展开精确分数），不是我写的 `24 | NDF | 半开`。修正测试期望后 3/3。产品行为正确，是测试期望写错。
3. 审计脚本初版两次报错：`sys.addauditor` 不存在（应为 `sys.addaudithook`）；`sys.removeaudithook` 不存在（审计钩子进程内永久，改为不移除）。修正后 PASS。

## 下一任务 T013 的依赖

- T013（独立 AI 代码审查与修复）可直接使用本卡的成果：
  - 全量门禁一键复跑：命令 1–4（见 `commands.txt`）；Python 434、vitest 24、Oracle 41、E2E 3、fixtures 40/40、hash 100/100。
  - 变异地图：`tests/python/test_mutations.py`（§8.3 15 项逐项命名，含既有佐证引用）——审查者可按表抽查任一变异是否真的会被捕获。
  - E2E 全流程：`web/tests/e2e/full-flow.e2e.ts`（§8.4 10 步合一）+ `export.e2e.ts`；离线证据 `evidence/offline/e2e-network-requests.json`（外部请求 0）与 `file-access-audit.json`（视频文件 0）。
  - 性能基线：`evidence/performance/performance.csv` / `performance.md`（fixtures P95 0.474 ms；500 段 × 14 假设 P95 261.704 ms）。
  - 本地运行：`PYTHONPATH=src_py python3 -m frameshift serve --host 127.0.0.1 --port 8765`（本 VM 无裸 `python`，用 `python3`；包未安装，必须加 `PYTHONPATH=src_py`）；浏览器打开 `http://127.0.0.1:8765`，静态根目录为 `web/dist`（本卡已重建，`index-DhH0P9eq.js`）。
  - 注意：`npm run test:e2e` 要求先 `npm run build`；`test_live_static_asset` 现从 `dist/index.html` 读文件名，重建后无需再改测试。
  - 审查范围提示（非指令）：core 算法自 S0 以来未动（本卡零改动），审查重点仍是 T002–T011 的冻结实现；本卡新增的只是测试与证据脚本。

## 结果 commit 说明

一个文件无法包含其自身所在 commit 的 hash（hash 定点问题：commit hash 由包含该文件的 tree 决定），因此本卡不用 `amend`。实际做法是两个 commit，不做任何 amend（沿用 T005–T011 的做法）：

1. **T012 工作 commit**（消息即任务要求的格式，含真实测试数）：包含全部测试泛化、变异套件、E2E、证据脚本与三处证据目录，及除 `result_commit.txt` / `changed_files.txt` 外的全部交接包文件。其 hash 即 `result_commit.txt` 所填之值，也是本 HANDOFF 所述“结果 commit”。
2. **打包 commit**（仅新增 `result_commit.txt` 与 `changed_files.txt`，消息 `T012: record result commit hash`）：最终 HEAD；除这两个文件外不改任何内容。

`result_commit.txt` 因此命名的是包含全部 T012 实现与证据的工作 commit（在 `git log` 中可见，是最终 HEAD 的父 commit），而非一个被 amend 替换掉的旧 hash。两个 hash 均记录在 `result_commit.txt` 的注释行与本节，`git log --oneline -3` 可核对。
