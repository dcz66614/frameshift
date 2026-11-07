# P017-T012 已知限制（known_limits.md）

如实记录，不伪造覆盖、不掩盖缺口。

1. **Windows NOT_TESTED**：全部验收在本 Linux 云 VM 上跑出；项目书目标平台 Windows 11 未实测。T014 发布时须按原计划标注。
2. **性能数字是本 VM 的单次测量**：fixtures P95 0.474 ms、500 段 × 14 假设 P95 261.704 ms。两次运行之间 stress P95 有波动（首次 297.116 ms，落盘的第二次 261.704 ms），来自本 VM 负载；两者都远低于 2000 ms 目标，结论不受影响，但数字不应被当作跨机器的保证。测量只包 `frameshift.analyze()`，不含 HTTP 往返与浏览器渲染。
3. **文件访问审计的范围**：`audit-file-access.py` 只覆盖进程内 `analyze()` 对 40 fixtures 的运行（期间打开的 40 个路径恰好全是 fixture JSON）。浏览器端的离线性由 E2E 请求拦截覆盖（12 个请求全 loopback），不是由本审计覆盖；服务器端静态文件读取（`web/dist`）由 `test_live_static_asset` 与 E2E 的实际加载覆盖，未逐文件审计。
4. **E2E 依赖本机缓存 Chromium**：Playwright 通过 `executablePath` 启动 `~/.cache/ms-playwright` 的 chromium-1254（备选 1248），未联网下载浏览器；换机器需先备好缓存 Chromium 或设 `CHROME_PATH`。
5. **`test_live_static_asset` 泛化后仍要求先 build**：测试从 `web/dist/index.html` 读文件名；`web/dist` 不存在时会明确失败而非静默跳过。发布流程（T014）从冻结 commit 重建即可满足。
6. **变异测试的边界**：§8.3 的 15 项变异每项都有至少一个会随变异失败的精确断言，但这不等于“已实际注入全部变异并观察失败”——本卡没有真的把 core 算法改坏再跑（禁止改 core 算法的卡面约束）。区分值均取自冻结的精确期望（与既有套件的独立断言交叉印证），不是事后凑数。
7. **USER_VALUE_NOT_MEASURED 保留**：全部证据只证明算法在声明模型内的正确性与离线/性能门禁，不证明真实用户价值、采用率或节省时间。
8. **真人参与者 0**：全程无真人访谈、试用、评审或对照实验；E2E 全部自动化。
9. **未做的事**：未动 core 算法、Oracle、冻结 fixtures；未加新依赖；未向 Drive/GitHub 上传；未启动 T013。
