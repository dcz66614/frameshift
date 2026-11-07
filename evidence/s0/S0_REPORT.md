# P017 FrameShift — S0 硬门报告（evidence/s0/S0_REPORT.md）

- **任务：** T003（S0 的最后一张卡；T001、T002 已通过验收）
- **Base commit：** `a615868`（T002）
- **规格：** PROJECT_BOOK v1.0.0 §0.2、IMPLEMENTATION_PLAN v1.0.0 §0.3（9 项 S0 门槛）
- **结论：S0 = PASS**（9/9 通过；逐项证据如下）

> 判定规则：S0 任一项不满足即 `S0=FAIL / STOP`。本报告逐项给出 PASS/FAIL 与证据指针，
> 不伪造、不四舍五入、不以解释性文字豁免。

## 门槛逐项核对

### (1) 40 组合成 fixtures 中全部固定时间码边界转换正确 — PASS

- 证据：`python3 -m frameshift verify-fixtures --oracle web/oracle`，退出码 0，
  `verify-fixtures: 40/40 fixtures pass`，FS-001–FS-040 每行均为
  `PASS (oracle==expected, python==expected)`。
- 冻结期望来自项目书 §7 手算示例（§7.1/§7.2/§7.3/§7.4）与 §5 公式手算，
  不是由 Oracle 生成；Oracle 输出与 Python 核心黑盒值分别与期望逐项比对，
  三方一致。覆盖：5 种速率、7 个合法组合、DF 分钟边界、59.94 pair、端点语义。
- 另：`cd web && npm run test:oracle`，41/41 通过（40 fixtures + 文件存在性检查），退出码 0。
- 详情见 `evidence/s0/oracle-report.md` §3。

### (2) 最短漂移见证能定位最早分叉剪辑边界和目标帧坐标 — PASS

- FS-025：前缀 1，段 C001，假设对 `24/1|NDF|HALF_OPEN` vs `24000/1001|NDF|HALF_OPEN`，
  边界 `86400000/1001` vs `86400/1`，Δ `86400/1001`，最早不同帧 86313。
- FS-026：前缀 1，Δ 108，最早不同帧 107892。FS-027：前缀 1，Δ 1，最早不同帧 50。
- FS-028：两段用例，第 1 段双方相同（900 帧），首个差异在第 2 段（2698 vs 2700），
  前缀 2——证明 witness 取最短前缀而非任意前缀。
- 以上 witness 均由 Oracle 输出并与冻结期望逐字比对（`verify-fixtures` 40/40 的一部分），
  详情见 `oracle-report.md` §4。

### (3) 29.97 DF 与 59.94 pair DF 能区分标签跳跃与实际帧缺失 — PASS

- FS-031：29.97 DF `00:00:59;29 → 00:01:00;02`，实际 1 = 预期 1 → `LABEL_SKIP_ONLY`。
- FS-032：同上至 `00:01:00;03`，实际 2 > 预期 1 → `ACTUAL_FRAME_GAP`，缺 1 帧。
- FS-033：59.94 pair DF `00:00:59;29 → 00:01:00;02`，实际 2 = 预期 2 → `LABEL_SKIP_ONLY`。
- FS-034：同上至 `00:01:00;03`，实际 4 > 预期 2 → `ACTUAL_FRAME_GAP`，缺 2 帧。
- FS-035 `CONTIGUOUS`、FS-036 `DUPLICATE_OR_REVERSED`、FS-030 `RESOLUTION_INSUFFICIENT` 亦通过。
- 分类只凭显式 `continuity_assertion`；无断言的用例不作缺失判断（§5.7）。

### (4) 无法唯一判定的时间基准返回 AMBIGUOUS — PASS

- FS-025（source UNKNOWN，7 假设，结果不同）→ `AMBIGUOUS`，`hypothesis_count = 7`。
- FS-026（mode UNKNOWN）→ `AMBIGUOUS`，2 假设。FS-027（endpoint UNKNOWN）→ `AMBIGUOUS`，2 假设。
- Oracle 不自动猜测、不推荐"最可能"假设；三者均在 `verify-fixtures` 中与冻结期望比对通过。

### (5) 23.976 / 24 / 25 的 DF 组合明确拒绝 — PASS

- FS-017（23.976 + DF）、FS-018（24 + DF）、FS-019（25 + DF）→
  `NO_VALID_HYPOTHESIS` / `DECLARATION_CONFLICT`，未被静默改写为 NDF。
- Python 黑盒侧：`get_profile_for_mode(rate, "DF")` 抛出 `InvalidCombinationError`，三者一致。

### (6) 59.94 full-frame 00–59 明确拒绝，不静默当作 pair — PASS

- FS-039：`00:00:00:45`（FF=45）→ `UNSUPPORTED_59_94_FULL_FRAME_PROFILE`，`INVALID_INPUT`。
- Python 黑盒侧：`label_to_picture_frame_index("00:00:00:45", "60000/1001", "NDF")`
  抛出 `Unsupported59_94FullFrameProfileError`，一致。
- FS-030 另覆盖 pair 分辨率边界：奇数预期步长 → `RESOLUTION_INSUFFICIENT`。

### (7) 同一输入 100 次运行 SHA-256 100/100 一致 — PASS

- 证据：`python3 -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100`，退出码 0：
  ```text
  repeat-hash: 100 runs, 1 distinct SHA-256
  repeat-hash: sha256=71c1c95fef850225ac9664d5e433e87fc2086c71f6fde7d0b6f3c8ed8c98bd93
  repeat-hash: 100/100 identical
  ```
- 该命令真实跑 Oracle 100 次（每次经 node 重新执行 `--all`），对规范化输出（稳定 key 序 JSON）
  取 SHA-256 后比较；不是恒过 stub。Oracle 与 harness 均不含 wall-clock 时间、随机 ID。

### (8) 运行时外部网络请求 0、真实视频读取 0 — PASS

- 静态证据（本机实测）：
  - `grep -rnE "fetch\(|XMLHttpRequest|WebSocket|http\.request|urllib|requests\.|socket\.|axios"`
    对 `src_py/frameshift/__main__.py`、`web/oracle/`、`tests/python/` → **0 命中**。
  - `grep -rniE "\.(mp4|mov|mkv|avi|mxf|mp3|wav)\b|VideoCapture|ffmpeg|ffprobe"`
    对 `src_py/`、`web/oracle/` → **0 命中**。
  - 仓库内视频文件：`find`（排除 `node_modules`、`.git`）按 `*.mp4|*.mov|*.mkv|*.avi` → **0 个**。
  - 全部 40 fixtures 均为虚构合成时间码 JSON，不含媒体路径。
- 运行证据：四条验收命令均在本地离线运行；`verify-fixtures` / `repeat-hash` 只调用本地
  `node` 与本地 `tsc`（`npm run build:oracle`，无网络安装——T003 未引入新依赖），
  不发起任何外部请求；Oracle 与 harness 均不读取除 fixture JSON 与源码外的文件。

### (9) 真人参与者 0 — PASS

- T003 全程 0 名真人参与者：无访谈、无试用、无评审、无对照实验。
- 全部验证使用合成 fixtures、确定性算法、独立 Oracle 与自动化断言。
- `USER_VALUE_NOT_MEASURED` 在全部输出中保留。

## 验收命令总览（全部真实运行，退出码 0）

| 命令 | 结果 |
|---|---|
| `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` | 48 tests，OK（T001/T002 的 48 个测试未被破坏） |
| `cd web && npm run test:oracle` | 41/41 通过 |
| `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` | 40/40 fixtures 通过 |
| `PYTHONPATH=src_py python3 -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100` | 100/100 hash 一致，`71c1c95f…8c98bd93` |

另核查：`cd web && npm run test`（默认 T001 smoke）1/1 通过；`git diff HEAD` 对禁改文件
（`rates.py`、`timecode.py`、`tests/python/`、UI）为空。

## S0 结论

**S0 = PASS。** 9 项门槛全部通过。按 IMPLEMENTATION_PLAN §0.3，T004–T014 可解锁；
本任务不启动后续任务，仅交付 T003 并记录结论。

## 隔离红线遵守情况

- 本会话（T003 施工员）**未打开** `src_py/frameshift/rates.py`、
  `src_py/frameshift/timecode.py` 的文件内容，也**未打开** `tests/python/test_timecode*.py`。
- 唯一接触：`grep -n "^def \|^class "`（仅签名行）与 `inspect.signature`（仅签名），
  以及以黑盒方式调用公开 API 做对照（`verify-fixtures` 的 Python 侧）。
- Oracle 实现只依据项目书 §4–§7 文字契约；隔离由本报告如实记录，供复核。
