# P017 FrameShift — T003 Oracle 对照报告（evidence/s0/oracle-report.md）

- **任务：** T003 — S0 独立整数帧 Reference Oracle、40 fixtures 与硬门报告
- **Base commit：** `a615868`（T002）
- **规格：** PROJECT_BOOK v1.0.0 §4–§7、IMPLEMENTATION_PLAN v1.0.0 §0.3 / §6 / §8.1
- **结论：Oracle 与 Python 核心逐项对照 40/40 通过；Vitest 41/41 通过。**

## 1. Oracle 独立性说明

- Oracle 作者是与 T002 不同的全新会话。本会话**从未打开** `src_py/frameshift/rates.py`、
  `src_py/frameshift/timecode.py` 的文件内容，也**从未打开** `tests/python/test_timecode*.py`。
  唯一接触是：用 `grep -n "^def \|^class "` 列出上述两个文件的公开函数名/类名（仅签名行），
  以及用 `inspect.signature` 打印公开函数的签名——两者都不包含实现体。
- Oracle 完全依据项目书 §4–§7 的文字契约从零独立实现：
  TypeScript `BigInt` 有理数（`web/oracle/rational.ts`），与 Python `Fraction` 是不同语言、
  不同数据结构；不导入 Python 代码、不复用主引擎中间值、不调用主引擎。
- 双方唯一共享物：输入 fixtures（`tests/fixtures/FS-*.json`）与冻结的数学契约。
- 对照 harness（`src_py/frameshift/__main__.py` 的 `verify-fixtures`）**可以** import T002 公开 API
  做黑盒对照——这是任务明确允许的（"harness 可以 import T002 的公开 API 做黑盒对照"），
  且 harness 与 Oracle 本身是分离的：Oracle 的 Vitest 测试（`web/oracle/fixturesOracle.test.ts`）
  只跑 Oracle、不碰 Python。

## 2. 交付文件

| 文件 | 字节 | 说明 |
|---|---:|---|
| `web/oracle/rational.ts` | 3,071 | BigInt 有理数：加减乘除、比较、规范化 `"n/d"` 字符串、稳定 key 序 canonical JSON |
| `web/oracle/timecodeOracle.ts` | 23,953 | 独立参考算法：5 profiles、7 合法组合、§5.2/§5.3/§4.5/§5.4/§5.5/§5.6/§5.7 |
| `web/oracle/cli.ts` | 1,621 | node 运行器：`--fixture <file>` / `--all <dir>`，只输出 Oracle 自身计算结果 |
| `web/oracle/node-shims.d.ts` | 783 | 仅 CLI 所需的最小 Node 类型 shim；T003 未引入新依赖（无 `@types/node`） |
| `web/oracle/fixturesOracle.test.ts` | 2,662 | Vitest：40 fixtures 逐项断言 + 文件存在性检查 |
| `web/vitest.oracle.config.ts` | 374 | 仅供 `test:oracle` 的 Vitest 配置；默认 `npm test` 不受影响 |
| `web/package.json` | — | 新增 `test:oracle` 与 `build:oracle` 脚本（其余不动） |
| `src_py/frameshift/__main__.py` | 11,640 | `verify-fixtures` / `repeat-hash` 两个子命令；其他子命令（含 T009 的 `serve`）仍 exit 2 |
| `tests/fixtures/FS-001.json`–`FS-040.json` | 108,982 合计 | 40 组合成 fixtures（见 §3） |
| `.gitignore` | +1 行 | `web/oracle/dist/`（tsc 生成物，不提交） |

未修改：`src_py/frameshift/rates.py`、`timecode.py`、全部 `tests/python/`、UI（`web/src/`）、
规格与 S0 标准。`git diff HEAD` 对上述禁改文件为空（已核查）。

## 3. 40 fixtures 覆盖清单

期望值来源：项目书 §7 手算示例（§7.1/§7.2/§7.3/§7.4 数值）或按 §5 公式手算的结果，
另经 Python 核心黑盒对照复核。期望值**不是**由 Oracle 生成；生成脚本只做序列化，
且已删除（不留自证工具）。

| Fixture | 主题 | 冻结期望（关键值） | Oracle | Python |
|---|---|---|---|---|
| FS-001 | 23.976 NDF 1 秒 | 24 帧，`1001/1000` s | PASS | PASS |
| FS-002 | 24 NDF 1 秒 | 24 帧，`1/1` s | PASS | PASS |
| FS-003 | 25 NDF 1 秒 | 25 帧，`1/1` s | PASS | PASS |
| FS-004 | 29.97 NDF 1 秒 | 30 帧，`1001/1000` s | PASS | PASS |
| FS-005 | 29.97 DF 跨 1 分钟 | 1800 帧，`3003/50` s | PASS | PASS |
| FS-006 | 59.94 NDF pair 1 秒 | 30 标签 = 60 帧 | PASS | PASS |
| FS-007 | 59.94 DF pair 跨 1 分钟 | 3600 帧，`3003/50` s | PASS | PASS |
| FS-008 | 23.976 NDF 1 小时（§7.1） | 86,400 帧，`18018/5` s | PASS | PASS |
| FS-009 | 29.97 NDF 1 小时（§7.2） | 108,000 帧 | PASS | PASS |
| FS-010 | 29.97 DF 1 小时（§7.2） | 107,892 帧，`8999991/2500` s | PASS | PASS |
| FS-011 | 59.94 DF pair 1 小时（§7.3） | 215,784 帧 | PASS | PASS |
| FS-012 | 29.97 DF 01:00:00 非法 | `INVALID_DF_LABEL` | PASS | PASS（`InvalidTimecodeError`） |
| FS-013 | 29.97 DF 01:00:01 非法 | `INVALID_DF_LABEL` | PASS | PASS（同上） |
| FS-014 | 29.97 DF 10:00:00 合法 | 标签 17982，1 帧 | PASS | PASS |
| FS-015 | 59.94 DF 01:00:00 非法 | `INVALID_DF_LABEL` | PASS | PASS（`InvalidTimecodeError`） |
| FS-016 | 59.94 DF 10:00:00 合法 | 标签 17982，35964 帧，2 帧 | PASS | PASS |
| FS-017 | 23.976 + DF | `NO_VALID_HYPOTHESIS` / `DECLARATION_CONFLICT` | PASS | PASS（`InvalidCombinationError`） |
| FS-018 | 24 + DF | 同上 | PASS | PASS（同上） |
| FS-019 | 25 + DF | 同上 | PASS | PASS（同上） |
| FS-020 | 29.97 CLOSED in=100 out=150（§7.4） | 51 帧 | PASS | PASS |
| FS-021 | 29.97 HALF_OPEN in=100 out=150（§7.4） | 50 帧 | PASS | PASS |
| FS-022 | CLOSED 单地址 | 1 帧 | PASS | PASS |
| FS-023 | HALF_OPEN in=out | `INVALID_INTERVAL` | PASS | PASS（索引相等） |
| FS-024 | 反向区间 | `INVALID_INTERVAL` | PASS | PASS（out < in） |
| FS-025 | source UNKNOWN 1 小时（§7.1/§7.5） | 7 假设，`AMBIGUOUS`，见证见 §4 | PASS | PASS |
| FS-026 | mode UNKNOWN 29.97 1 小时 | 2 假设，`AMBIGUOUS`，Δ108 | PASS | PASS |
| FS-027 | endpoint UNKNOWN in=100 out=150 | 2 假设，`AMBIGUOUS`，Δ1 | PASS | PASS |
| FS-028 | 两段累计漂移 | 首个差异在第 2 段，2698 vs 2700 | PASS | PASS |
| FS-029 | 目标帧 OFF_GRID | `1000/1001`，不舍入 | PASS | PASS |
| FS-030 | 59.94 pair 奇数步长 | `RESOLUTION_INSUFFICIENT` | PASS | PASS（Oracle 侧断言；Python 核心尚无 continuity 模块） |
| FS-031 | 29.97 DF label skip only（§5.7） | `LABEL_SKIP_ONLY`，实际 1，预期 1 | PASS | PASS（同上） |
| FS-032 | 29.97 DF actual gap（§5.7） | `ACTUAL_FRAME_GAP`，缺 1 | PASS | PASS（同上） |
| FS-033 | 59.94 pair DF label skip only（§5.7） | `LABEL_SKIP_ONLY`，实际 2，预期 2 | PASS | PASS（同上） |
| FS-034 | 59.94 pair DF actual gap | `ACTUAL_FRAME_GAP`，缺 2 | PASS | PASS（同上） |
| FS-035 | NDF 连续标签 | `CONTIGUOUS` | PASS | PASS（同上） |
| FS-036 | 重复 / 倒退标签 | `DUPLICATE_OR_REVERSED` | PASS | PASS（同上） |
| FS-037 | 源/目标不同速率 | `30000/1001`，OFF_GRID | PASS | PASS |
| FS-038 | 分隔符与 mode hint 冲突 | `SEPARATOR_STYLE_MISMATCH` 警告，声明获胜 | PASS | —（警告是 Oracle 侧语义，Python 侧无对应字段） |
| FS-039 | 59.94 00–59 full-frame 标签 | `UNSUPPORTED_59_94_FULL_FRAME_PROFILE` | PASS | PASS（`Unsupported59_94FullFrameProfileError`） |
| FS-040 | 501 segments | `BOUNDED_INCOMPLETE` / `SEGMENT_LIMIT_EXCEEDED` | PASS | PASS（段数 > 500） |

注：FS-030–FS-036 的 continuity 分类目前只有 Oracle 实现（T005 的 `continuity.py`
尚未开发）；Python 黑盒对照覆盖这些用例的标签→画面帧转换、时长与目标边界，
分类字段本身由 Oracle 对照冻结期望。`verify-fixtures` 的 Python 侧不对
`continuity_findings` 做 Python 断言——报告中如实说明，不冒充已对照。

## 4. 最短漂移见证（逐项核对）

- **FS-025：** 7 个假设按 `hypothesis_id` 字典序排列，首对为
  `24/1|NDF|HALF_OPEN`（边界 `86400000/1001`）与 `24000/1001|NDF|HALF_OPEN`（边界 `86400/1`）——
  字典序中 `'/'`（0x2F）小于 `'0'`（0x30），故 `24/1` 在前。`delta = 86400/1001`，
  `first_different_picture_frame = 86313`（= floor(`86400000/1001`)，与项目书 §6.3 示意一致）。
  前缀 1，段 C001。
- **FS-026：** 唯一假设对 DF（`107892/1`）vs NDF（`108000/1`），Δ `108/1`，最早不同帧 107892，前缀 1。
- **FS-027：** CLOSED（`51/1`）vs HALF_OPEN（`50/1`），Δ `1/1`，最早不同帧 50，前缀 1。
- **FS-028：** 第 1 段双方均为 900 帧、边界 `900/1`（无差异）；第 2 段 DF 累计 `2698/1` vs NDF `2700/1`，
  Δ `2/1`，最早不同帧 2698，前缀 2，段 C002——证明 witness 取最短前缀而非第一段。

## 5. 不一致及处理

对照过程中出现的**唯一**一批不一致（12 个 fixture：FS-005/007/010/011/012/013/014/015/016/017/018/019）：

- 现象：Oracle 对使用 `:` 分隔符的 DF 声明用例报出 `SEPARATOR_STYLE_MISMATCH` 警告，冻结期望为无警告。
- 查明：Oracle 初版把 `:` 当作 NDF 的语法标记。按 §5.5，分隔符只是语法提示；`:` 是通用分隔符，
  DF 与 NDF 标签都使用，`:` 不能作为 DF 的反证；只有 `;` 才是 DF 的明确标记。
  是 Oracle 的规则错，不是期望值错。
- 修正：Oracle 改为仅当显式声明 NDF 且标签实际使用 `;` 时才警告（FS-038 仍正确触发）；
  **期望值未动**。修正后 40/40 通过。
- 另有两处构建期类型错误（`allowedModes` 类型含 `UNKNOWN`；`enumerateHypotheses` 的字面量类型推断），
  在 Oracle 内部修正；不涉及语义。

除此之外，Oracle 输出与冻结期望、Python 黑盒值三方**零不一致**。

## 6. 冻结的语义约定（Oracle 与规格的对齐点，供 T004+ 复用）

1. 精确分数一律规范化 `"n/d"` 形式，整数也写作 `"86400/1"`；不输出 JSON number 精确时间。
2. 假设 id 为 `"<rate>|<mode>|<endpoint>"`，字典序；witness 选择：最短前缀 → 假设对字典序 → 最早不同边界。
3. `first_different_picture_frame`：两侧累计边界 floor 不同时取 `min(floor(A), floor(B))`
   （与 §6.3 的 86313 示例一致）；floor 相同但边界不同时报 `SUBFRAME_BOUNDARY_DIVERGENCE` 且不伪造整数帧号；
   边界相同但源帧不同时取较小的源帧索引。
4. 分隔符：`;` 提示 DF，`:` 中性；显式声明永远优先于分隔符提示，冲突只警告（NDF + `;`），不擅自改写。
5. 连续性只凭显式 `continuity_assertion` 分类；`missing_picture_frames = actual − expected`
   （负值表示短缺）；59.94 pair 下奇数预期步长为 `RESOLUTION_INSUFFICIENT`（`missing` 为 null）。
6. 错误码映射（Oracle ↔ Python 黑盒信号）：`INVALID_DF_LABEL` ↔ `InvalidTimecodeError`；
   `DECLARATION_CONFLICT` ↔ `InvalidCombinationError`（其 `code` 为 `INVALID_RATE_MODE_COMBINATION`）；
   `UNSUPPORTED_59_94_FULL_FRAME_PROFILE` ↔ 同名 Python 异常；`INVALID_INTERVAL` /
   `SEGMENT_LIMIT_EXCEEDED` 由 Oracle 判定、Python 侧以索引/段数核对。
7. `user_value_status` 恒为 `USER_VALUE_NOT_MEASURED`；输出不含 wall-clock 时间、随机 ID。

## 7. 验收命令与真实结果

```text
$ PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v
Ran 48 tests in 1.687s — OK (exit 0)

$ cd web && npm run test:oracle
Test Files 1 passed (1) / Tests 41 passed (41) (exit 0)

$ PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle
FS-001..FS-040 全部 PASS (oracle==expected, python==expected)
verify-fixtures: 40/40 fixtures pass (exit 0)

$ PYTHONPATH=src_py python3 -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100
repeat-hash: 100 runs, 1 distinct SHA-256
repeat-hash: sha256=71c1c95fef850225ac9664d5e433e87fc2086c71f6fde7d0b6f3c8ed8c98bd93
repeat-hash: 100/100 identical (exit 0)
```

## 8. 已知限制

- 59.94 的外部一画面帧分辨率扩展不在 MVP 范围内（§4.2）；奇数画面帧边界按
  `PAIR_RESOLUTION_LIMIT` / `RESOLUTION_INSUFFICIENT` / `OFF_GRID` 处理，不伪装成 1 帧分辨率。
- `repeat-hash` 校验的是 Oracle 对 40 fixtures 的规范化输出 hash（T008 的 `canonical.py`
  尚未开发，Python 侧尚无 `run_hash`）；同一输入 100 次运行的一致性已由本命令真实证明。
- 离线/媒体证据见 `evidence/s0/S0_REPORT.md` 第 8 项。
