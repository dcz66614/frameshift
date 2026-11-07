# P017-T009 已知限制

1. **静态 UI 仍是 T001 骨架**：`/` 与 `/assets/*` 服务的是 `web/dist` 已构建的 T001 骨架页面（标题 “FrameShift 帧界镜 (P017) — skeleton”），不是 T010 的交互 UI。T009 只负责“能服务静态构建产物”；真正的声明输入 / 假设矩阵 / 见证视图由 T010 实现。若 `web/dist` 不存在，静态请求返回 404 `STATIC_NOT_BUILT`，API 仍可用。
2. **`/api/export` 的 Markdown 报告是 T009 的最小实现**：内容固定为场景、状态、合法假设、被剔除假设、最短见证、连续性诊断、警告与 `run_hash`；T011 可在此基础上扩展报告模板，但不得改变已冻结的分析字段。JSON 导出即规范化分析结果，与 `/api/analyze` 逐字节一致的字段集。
3. **`/api/validate` 的 `valid` 定义**：仅当分析状态为 `AMBIGUOUS` 或 `UNAMBIGUOUS_WITHIN_MODEL` 时为 true；`NO_VALID_HYPOTHESIS` / `BOUNDED_INCOMPLETE` / `INVALID_INPUT` 均为 false，并原样返回分析的 `error_code`。这不是独立的 schema 校验器——它复用冻结的 `analyze()`，保证 validate 与 analyze 永不互相矛盾。
4. **Host / Origin 检查是第二层防线**：socket 本身只绑定 loopback（第一层，见 `validate_bind_host`）；HTTP 层的 Host/Origin 检查只拒绝“已出现且非 loopback”的值，缺失 Host（HTTP/1.0）或缺失 Origin 时放行，因为 socket 已保证对端只能是本机。不要把这一层误读为唯一的绑定保证。
5. **请求体上限 1 MiB**：超过 `MAX_BODY_BYTES`（1,000,000 字节）直接 413，不解析。500 段清单远小于此上限；如未来清单变大，应由新任务卡调整上限并记录 ADR，不得在 T009 之后悄悄放宽。
6. **单进程、线程化、无 TLS**：`ThreadingHTTPServer`，HTTP 明文，仅供本机 loopback 使用；不做认证、不做速率限制、不持久化任何输入。日志只记方法/路径/状态码/字节数，绝不记请求体。不要把它暴露到局域网或公网——`--host 0.0.0.0` 会被拒绝，但这不能替代部署层面的隔离。
7. **见证 A/B 顺序**：最短见证的假设对按规范化 `hypothesis_id` 字典序排列，因此 FS-025 的 A 是 `24/1|NDF|HALF_OPEN`（边界 `86400000/1001`），B 是 `24000/1001|NDF|HALF_OPEN`（边界 `86400/1`）。项目书 §6.3 的示意按另一顺序列出 A/B，那只是示意数值顺序，不是已运行结果；以冻结 witness 的排序规则为准。
8. **分析层行为全部继承 T008**：包括缺 hint 键报 `INVALID_INPUT`（而非 Oracle 的 `NO_VALID_HYPOTHESIS`）、schema 不匹配沿用冻结 code `INVALID_TIMECODE`、target 必须是规范 rate id（显示名 `"29.97"` 不接受）。T009 未改动这些语义，详见 T008 交接 `known_limits.md`。
9. **性能未计时**：500 段 × 14 假设的压力性能未在本卡测量（项目书 §10.1 的目标由 T012 实测）；本卡只验证正确性与绑定约束。
10. **Windows `NOT_TESTED`**：本卡全部验收在 Muse 云 VM（Linux，Python 3.12.3）上运行；Windows 运行方式按项目书 §9.2 的 `python -m frameshift serve` 命令，T012 再做环境门禁。
