# P017-T009 交接包 — S3 Python loopback API

> 任务：T009 Python loopback API（项目书 §6.4 / §9.2 / §11；实施计划 §1 决策 4、§4 文件归属、T009 卡片、§7 交接格式）
> Base commit：`219f6f0`（T008，`git log` 实测 `219f6f0bf7537b14d96ca7669df8e0e037feba8d`）
> 结果 commit：见 `result_commit.txt`（T009 工作 commit；另见末尾“结果 commit 说明”）
> 日期：2026-11-07；施工员：T009（全新会话）；S3 第一张卡。

## 完成项

- [x] `src_py/frameshift/api.py` 由 5 行空桩替换为完整实现（纯请求处理，无 I/O、无 socket、无模型调用，标准库 only）：
  - `GET /api/health`：`status: ok`、项目/规格/API/规范化版本、`offline: true`、`model_calls: 0`、`user_value_status: USER_VALUE_NOT_MEASURED`。
  - `GET /api/rates`：5 个精确 profile（§4.1 顺序，`picture_rate` 均为 `"num/den"` 字符串，无小数；59.94 `pictures_per_label: 2`、`nominal_label_rate: 30`）+ 7 个合法 (rate, mode) 组合。
  - `POST /api/validate`：复用冻结 `analyze()`，`valid` 仅当状态为 `AMBIGUOUS` / `UNAMBIGUOUS_WITHIN_MODEL`；其余状态原样返回分析的 `error_code`，不静默改写。
  - `POST /api/analyze`：直接返回冻结 `analyze(doc)` 的结果；`run_hash` 与 T008 完全一致，同一输入逐字节确定（FS-025：`sha256:bd341e0b…70d8c`）。
  - `POST /api/export`：`{"document": …, "format": "json"|"markdown"}`（裸 edit-list 也接受，默认 JSON；也支持 `?format=markdown`）；JSON 即规范化分析结果，Markdown 为确定性报告（含合法假设、最短见证精确分数、连续性分类、`run_hash`）；未知格式 400 `INVALID_EXPORT_FORMAT`。
  - 错误映射：畸形 JSON / `NaN` / 非 UTF-8 → 400 `INVALID_JSON`；未知路径 → 404；错误方法 → 405；超 1 MiB 请求体 → 413 `BODY_TOO_LARGE`；非 loopback Host/Origin → 403 `FORBIDDEN_HOST` / `FORBIDDEN_ORIGIN`。畸形分析输入不是传输错误：返回 HTTP 200，体内状态为 `INVALID_INPUT`。
  - 无 `float` 真值：模块源码扫描锁定无 `float(` / `round(` / `requests` / `urllib.request`；JSON 体内的 float 交给 `analyze()` 映射为 `INVALID_INPUT`，永不静默转换。
  - 请求体永不写日志；hash 不混入请求时间、客户端信息或任何 HTTP 状态。
- [x] `src_py/frameshift/server.py` 由 6 行空桩替换为完整实现（标准库 `http.server`，运行时零第三方 Python 依赖）：
  - 只绑定 loopback：`validate_bind_host` 在建 socket 之前拒绝 `0.0.0.0`、局域网地址、公网地址与 DNS 名；`create_server` 绑定后二次核对实际地址；`--host 0.0.0.0` 实测退出码 2。
  - 静态服务：默认根目录 `web/dist`（已构建的 T001 骨架 UI），`/` 返回 200 `text/html`（含 “FrameShift”）；`..` 穿越、绝对路径与逃逸符号链接一律 404；无目录列表；`web/dist` 不存在时静态 404 `STATIC_NOT_BUILT`，API 仍可用。
  - 日志只记方法/路径/状态码（`smoke-server.log` 可查），不记请求体。
- [x] `src_py/frameshift/__main__.py` 增加 `serve` 子命令：`python -m frameshift serve [--host 127.0.0.1] [--port 8765] [--static-dir DIR]`；非 loopback host、非法/越界端口、未知参数均退出 2。`verify-fixtures` / `repeat-hash` 未改动。
- [x] 测试：`tests/python/test_api.py`（**57 个测试方法**），全部通过。覆盖纯路由、40 个冻结 fixtures 逐个与直接 `analyze()` 逐字段一致、FS-025 见证精确分数（A `24/1|NDF|HALF_OPEN` 边界 `86400000/1001`、B `24000/1001|NDF|HALF_OPEN` 边界 `86400/1`、差值 `86400/1001`）、hash 可复算、Host/Origin 拒绝表、绑定拒绝、CLI 退出码、真实 socket 上的 live server（含原始 socket  hostile Host → 403、超大体 → 413、静态穿越 → 404）。
- [x] 手动冒烟（端口 8765，亲自跑并记录）：health / rates / `/` / validate / analyze / export Markdown 全部 200；hostile Host 与 Origin 各 403；`--host 0.0.0.0` 退出 2；冒烟后服务已停，端口 8765 空闲、无残留进程。日志见 `smoke-curl.log` / `smoke-server.log`。
- [x] 全量回归：`PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` → **346/346**（T008 完成后的 289 个仍通过 + 本卡 57 个）。
- [x] S0 回归：`verify-fixtures` 仍为 **40/40**；`repeat-hash` 仍为 **100/100 一致**（`sha256=71c1c95f…`，与 S0 的 hash 相同）。

## 未完成项

- 无。T009 卡片的全部输出与完成定义均已达成（本地 API 可用，外部网络请求 0；五端点 + 静态服务 + loopback 拒绝证据齐全）。
- 不属本卡：T010 React UI（`web/src/**` 未动，`/` 目前仍是 T001 骨架页面）；T011 导入导出报告模板扩展（本卡的 Markdown 是最小实现）；T012 性能/离线/E2E 门禁。

## 修改文件

```text
M  src_py/frameshift/api.py
M  src_py/frameshift/server.py
M  src_py/frameshift/__main__.py
A  tests/python/test_api.py
A  evidence/handoffs/P017-T009/            (本交接包)
```

完整清单见 `changed_files.txt`；逐文件 SHA-256 见 `SHA256SUMS.txt`（实现 / 测试 / 交接文件）。
未改动：`rates.py`、`timecode.py`（T002）、`intervals.py`（T004）、`continuity.py`（T005）、`hypotheses.py`（T006）、`witness.py`（T007）、`canonical.py` 与 `analyze.py`（T008 已冻结）、`web/oracle/**`（T003 Oracle）、`web/src/**`（UI）、`tests/fixtures/FS-*.json`（冻结）。

## 验收命令与真实结果

执行目录 `/home/hatch/workspace/p017-frameshift/`；退出码见 `exit_codes.txt`（全部为 0；冒烟的 `--host 0.0.0.0` 拒绝退出码为 2，见 `smoke-curl.log` 末尾）。

| # | 命令 | 退出码 | 真实结果 |
|---|---|---|---|
| 1 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_api*.py" -v` | 0 | `Ran 57 tests — OK` |
| 2 | `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` | 0 | `Ran 346 tests — OK`（含 T008 完成后的 289 个） |
| 3 | `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` | 0 | `verify-fixtures: 40/40 fixtures pass` |
| 4 | `PYTHONPATH=src_py python3 -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100` | 0 | `repeat-hash: 100 runs, 1 distinct SHA-256` / `100/100 identical`，`sha256=71c1c95fef850225ac9664d5e433e87fc2086c71f6fde7d0b6f3c8ed8c98bd93` |
| 5 | 手动冒烟：`PYTHONPATH=src_py python3 -m frameshift serve --host 127.0.0.1 --port 8765` + curl 各端点 | 0（服务） | health/rates/`/`/validate/analyze/export 全部 HTTP 200；hostile Host/Origin 各 HTTP 403；服务已停，端口空闲 |
| 6 | `PYTHONPATH=src_py python3 -m frameshift serve --host 0.0.0.0 --port 8765` | 2 | `frameshift serve: refusing to bind non-loopback host '0.0.0.0': FrameShift serves 127.0.0.1 only` |

关键证据行（命令 5，节选自 `smoke-curl.log`）：

```text
{"analysis_schema":"frameshift.analysis/v1","api_version":"frameshift.api/v1","model_calls":0,"offline":true,"project_id":"P017","status":"ok",...}
HTTP:200
{"error_code":null,"hypothesis_count":7,"run_hash":"sha256:bd341e0b956b2faf672220410251cef3caed299c9c91b63d8f7ca26352470d8c","scenario_id":"FS-025","status":"AMBIGUOUS","valid":true,...}
HTTP:200
{"error":{"code":"FORBIDDEN_HOST","message":"non-loopback Host rejected: 'evil.example'"}}
HTTP:403
```

关键证据行（服务日志 `smoke-server.log`，只记方法/路径/状态，不记请求体）：

```text
frameshift serve: listening on http://127.0.0.1:8765 (loopback only; no external requests)
frameshift serve: 127.0.0.1 "GET /api/health HTTP/1.1" 200 -
frameshift serve: 127.0.0.1 "POST /api/analyze HTTP/1.1" 200 -
frameshift serve: 127.0.0.1 "GET /api/health HTTP/1.1" 403 -
```

## 日志位置

本包内：

- `stdout.log` / `stderr.log`：命令 1 的完整输出（unittest `-v` 明细写在 stderr，stdout 为空——这是 unittest 的真实行为，不是日志缺失）。
- `stdout-full.log` / `stderr-full.log`：命令 2 的完整输出（同上）。
- `exit_codes.txt`：命令 1–4 的退出码（均为 0，带命令标签）。
- `verify-fixtures.log` / `verify-fixtures.stderr.log`：命令 3 的输出。
- `repeat-hash.log` / `repeat-hash.stderr.log`：命令 4 的输出。
- `smoke-curl.log`：命令 5 的全部 curl 输出（含各端点响应与 hostile Host/Origin 403、`--host 0.0.0.0` 退出码 2）。
- `smoke-server.log`：命令 5 的服务进程日志（启动行 + 逐请求方法/路径/状态）。
- `test_summary.json`：测试计数汇总。
- `SHA256SUMS.txt`：实现 / 测试 / 交接文件的 SHA-256（`result_commit.txt` 除外，见下）。

## 已知限制

见 `known_limits.md`（要点：静态 UI 仍是 T001 骨架，T010 才做交互 UI；Markdown 报告是最小实现；`validate` 的 `valid` 定义复用分析状态；Host/Origin 检查是第二层防线，绑定才是第一层；请求体上限 1 MiB；单进程无 TLS、无认证，仅供本机；见证 A/B 按字典序；分析层行为全部继承 T008；性能未计时；Windows `NOT_TESTED`）。

## 失败回退点

- 回退：`git revert <result commit>` 或 `git reset --hard 219f6f0`（T008 base commit），即恢复 T008 冻结状态；本卡未创建分支，工作在一个 commit 内（另加一个仅记录 hash 的打包 commit，见下）。
- 回退后 `api.py` 与 `server.py` 恢复为 5–6 行空桩，`__main__.py` 的 `serve` 恢复为 NOT_IMPLEMENTED（退出 2），测试与交接包一并消失；T008 的 289 个测试与 40/40 fixtures 不受影响（回退点即 base commit 的实测状态）。
- 不得降级：本卡的回退即整体回到 T008 状态；任何部分修复都不得引入远程服务、不得监听 `0.0.0.0`、不得把分析逻辑重写进 API 层。

## 下一任务 T010 的依赖

- T010（React UI）可直接使用本卡冻结的 API 合同：
  - 服务启动：`PYTHONPATH=src_py python3 -m frameshift serve --host 127.0.0.1 --port 8765`（本 VM 无裸 `python`，用 `python3`；包未安装，必须加 `PYTHONPATH=src_py`）；浏览器打开 `http://127.0.0.1:8765`，静态根目录为 `web/dist`（T010 构建后重新生成）。
  - `GET /api/health` → `{"status": "ok", "api_version": "frameshift.api/v1", ...}`；`GET /api/rates` → 5 个精确 profile + 7 个合法组合（`picture_rate` 为 `"num/den"` 字符串，无小数）。
  - `POST /api/validate`（JSON edit-list）→ `{"valid": bool, "status", "error_code", "hypothesis_count", "segment_count", "warnings", "run_hash"}`；`valid` 仅当 `AMBIGUOUS` / `UNAMBIGUOUS_WITHIN_MODEL`。
  - `POST /api/analyze`（JSON edit-list）→ 完整 `frameshift.analysis/v1`（14 个固定字段，见 T008 交接；`run_hash` 可复算；畸形输入返回 HTTP 200 + 体内 `INVALID_INPUT`，不是 4xx）。
  - `POST /api/export`：`{"document": <edit-list>, "format": "json"|"markdown"}`，或裸 edit-list（默认 JSON），或 `?format=markdown`；JSON 与 analyze 字段集一致，Markdown 为确定性报告。
  - 传输错误码：400 `INVALID_JSON` / `INVALID_EXPORT_FORMAT`、403 `FORBIDDEN_HOST` / `FORBIDDEN_ORIGIN`、404 `NOT_FOUND`、405 `METHOD_NOT_ALLOWED`、413 `BODY_TOO_LARGE`（>1 MiB）。响应体均为规范化 JSON（`{"error": {"code", "message"}}`）。
  - UI 不得自行计算时间码或帧数，只显示 API 返回结果；精确分数以字符串形式原样显示，不得转 float 或四舍五入。
  - 注意：见证假设对按 `hypothesis_id` 字典序排列（FS-025 的 A 是 `24/1|NDF|HALF_OPEN`）；连续性 finding 的字段是 `id` / `hypothesis_id` / `classification`（不是 `assertion_id` / `status`）。
- T010 验收仍用 `cd web && npm run typecheck && npm run test && npm run build`；全量 Python 回归须保持 346 个测试通过。

## 结果 commit 说明

一个文件无法包含其自身所在 commit 的 hash（hash 定点问题：commit hash 由包含该文件的 tree 决定），因此本卡不用 `amend`（T004 的做法会使 `result_commit.txt` 变成 amend 前的旧 hash）。实际做法是两个 commit，不做任何 amend（沿用 T005–T008 的做法）：

1. **T009 工作 commit**（消息即任务要求的格式，含真实测试数）：包含 `api.py`、`server.py`、`__main__.py`、测试文件与除 `result_commit.txt` / `changed_files.txt` 外的全部交接包文件。其 hash 即 `result_commit.txt` 所填之值，也是本 HANDOFF 所述“结果 commit”。
2. **打包 commit**（仅新增 `result_commit.txt` 与 `changed_files.txt`，消息 `T009: record result commit hash`）：最终 HEAD；除这两个文件外不改任何内容。

`result_commit.txt` 因此命名的是包含全部 T009 实现与证据的工作 commit（在 `git log` 中可见，是最终 HEAD 的父 commit），而非一个被 amend 替换掉的旧 hash。两个 hash 均记录在 `result_commit.txt` 的注释行与本节，`git log --oneline -3` 可核对。
