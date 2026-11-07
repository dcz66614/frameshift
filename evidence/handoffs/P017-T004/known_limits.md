# T004 已知限制（known limits）

> 日期：2026-11-07；任务：P017-T004 区间端点语义。
> 以下限制均不阻断 T004 完成定义（所有端点结果与独立整数帧 Oracle 一致），
> 登记在此供 T005+ 与终审复核。

## 1. 本卡范围内的有意不做

- `intervals.py` 只做 §4.5 的端点语义（地址单位 → 画面帧、持续时间）。
  假设枚举（T006）、最短漂移见证（T007）、规范化与 hash（T008）均不在本卡范围；
  `interval_from_labels` 返回的 `IntervalResult` 不含累计目标时间线边界，
  累计边界由调用方用 `timecode.target_frame_coordinate` 逐段累加
  （fixture 测试中已这样做）。
- 59.94 pair 的奇数画面帧边界（`PAIR_RESOLUTION_LIMIT` / `OFF_GRID`）由
  T002 `timecode.py` 的反向转换负责；`intervals.py` 只接受整数标签索引，
  不接受“画面帧索引”输入，因此不存在奇数帧输入路径。本卡不新增
  picture-frame-index → interval 的入口（T005/T007 如需再议）。
- 端点名大小写与空白被归一化（`"closed"`、`" Half_Open "` 均接受，与
  `rates` 归一化 mode 的做法一致）；非 `CLOSED`/`HALF_OPEN`（含
  `"UNKNOWN"`）报 `INVALID_ENDPOINT`，不静默默认。

## 2. 依赖与冻结边界

- T002 的 `rates.py` / `timecode.py` 未改动；`web/oracle/**` 未改动；
  `web/src/**` 未改动；冻结的 FS-001…FS-040 未改动
  （`verify-fixtures` 仍为 40/40，见交接包日志）。
- Oracle 交叉核对使用 T003 冻结的 Oracle（`web/oracle/timecodeOracle.ts`，
  未改动），通过其 `--fixture` 单文件模式逐个比对 IV fixtures；
  Oracle 侧 `intervalPictureFrames` 接受画面帧索引并内部除以
  `picturesPerLabel`，Python 侧接受标签索引——两者在 IV 全部取值上一致，
  但输入形态不同（见 `oracle-crosscheck.py` 注释）。
- IV fixtures 与 FS fixtures 的 `expected.results` 结构相同，但 IV 只含单段；
  多段累计与最短见证属 T007，不在本卡验证。

## 3. 环境与命令

- 本 VM 无裸 `python` 命令且 `frameshift` 包未安装：所有 `frameshift` CLI
  命令须写成 `PYTHONPATH=src_py python3 -m frameshift …`
  （详见 `evidence/environment/ADR-T004.md`）。Windows 实测仍为 `NOT_TESTED`。
- `web/oracle/dist/` 为本地构建产物（gitignored），交叉核对前须
  `cd web && npm run build:oracle`（T004 已执行，退出码 0）。

## 4. 未验证项

- 性能：`intervals.py` 为纯整数算术，无性能门禁；500 段压力属 T012。
- E2E / 浏览器：无 UI 改动；Playwright 属 T012。
- `USER_VALUE_NOT_MEASURED` 与真人参与者 0 保持不变。

## 5. 失败回退点

- 回退：`git revert <result commit>` 或 `git reset --hard dbeebad`
  （S0 PASS base commit），即恢复 S0 冻结内核；T004 不留任何分支。
  本卡未创建分支，全部工作在一个 commit 内。
