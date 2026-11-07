# ADR-T004 — T004 验收命令的实际可跑形式（`python3` + `PYTHONPATH=src_py`）

> 日期：2026-11-07；作者：P017 T004 施工员；状态：已采纳。
> 原则（实施计划书 §1.14）：只调整版本组合并记录 ADR；不得改变产品技术边界。
> 本 ADR 只改命令拼写与文档，不改任何产品行为。

## ADR-004-1：规格的 `python -m …` 在本 Linux VM 上等价于 `PYTHONPATH=src_py python3 -m …`

- 背景：规格验收命令写的是 Windows 写法 `python -m unittest …` /
  `python -m frameshift …`。本 Linux 云 VM 上有两个差异，T001 的 ADR-T001
  只记录了第一个：
  1. 裸 `python` 命令不存在（`python --version` 退出码 127），只有
     `/usr/bin/python3`（3.12.3）与 `/usr/bin/python3.12`；
  2. `frameshift` 包没有安装（`src_py/` src-layout，`pyproject.toml`
     只声明了 `package-dir = {"" = "src_py"}`，从未执行 `pip install`），
     所以即使有 `python`，`python -m frameshift …` 也会报
     `ModuleNotFoundError`。单元测试不受影响，因为各测试模块按 T001 冻结
     的约定自行把 `src_py` 插到 `sys.path` 前端（见 `ADR-T001.md`
     ADR-001-7）；但直接跑 `python -m frameshift verify-fixtures` /
     `repeat-hash` / `serve` 的命令必须显式给出包路径。
- 决定：本 VM 上所有 `python -m frameshift …` 命令一律写成：

  ```sh
  PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle
  PYTHONPATH=src_py python3 -m frameshift repeat-hash --fixture-set tests/fixtures --runs 100
  ```

  单元测试命令仍为 `python3 -m unittest discover -s tests/python -v`
  （测试自带 `sys.path` 注入，`PYTHONPATH` 可加可不加；T004 验收按任务包
  要求统一加 `PYTHONPATH=src_py` 执行并记录）。Windows 上对应命令仍为
  `python -m …`（Windows 侧是否需要 `PYTHONPATH` / 安装步骤，待 Windows
  实测时再记录，当前为 `NOT_TESTED`）。
- 未做的事：没有创建 alias / shim / 符号链接去伪装 `python` 命令；没有
  执行 `pip install`（保持“运行时零第三方依赖、包未安装也能跑测试”的
  现状）；没有修改 `pyproject.toml` 的布局声明；没有修改任何产品代码。
- 验证（T004 实测，退出码均为 0）：
  - `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -p "test_intervals*.py" -v` → 28/28 OK；
  - `PYTHONPATH=src_py python3 -m unittest discover -s tests/python -v` → 76/76 OK（S0 的 48 个测试仍通过）；
  - `PYTHONPATH=src_py python3 -m frameshift verify-fixtures --oracle web/oracle` → 40/40 fixtures pass。
- 影响：无产品影响；仅文档与命令拼写。README.md 与
  `evidence/environment/environment.md` 已按此改写（见 ADR-004-2）。

## ADR-004-2：README 与 environment.md 的命令写法与阶段状态同步

- 背景：README 的状态行仍写“本仓库目前只有 T001 环境与工程骨架，无任何
  算法实现”，阶段状态仍写“T001 进行中；T002、T003 未启动”，与 S0 PASS
  （2026-11-07，T001–T003，40/40 fixtures，100/100 hash）的事实不符；
  `environment.md` §9 同样把 T002/T003 列为未启动。`environment.md`
  正文的命令表本身已是 `python3` 写法（§5），其中 `python --version`
  退出码 127 的行是故意保留的实测失败记录，不是可跑命令，无需改动；
  §8 的 `python -m …` 行明确标注为 Windows 目标命令（`NOT_TESTED`），
  保留原样。
- 决定：
  - README 状态行改为 S0 PASS + T004 已完成；阶段状态改为 S0 PASS、
    S1 T004 完成、T005 待启动；运行与验收一节补记 `PYTHONPATH=src_py`
    的 `frameshift` CLI 实际跑法；
  - `environment.md` §9 更新为 T002/T003 已完成（S0 PASS）、T004 已完成，
    并补记 §2.2（`PYTHONPATH=src_py` 的原因，指向 ADR-004-1）。
- 影响：仅文字；不改产品行为，不改任何已冻结的 fixtures 或 Oracle。

## ADR-004-3：端点 fixtures 放在 `tests/fixtures/intervals/`，不动冻结的 FS-001…FS-040

- 背景：实施计划书 §4 规定 `tests/fixtures/**` 由 T003 冻结，冻结后只能
  由新修复任务更新并重算 hash；同时 `verify-fixtures` 门禁要求恰好 40 个
  `FS-*.json` 通过。T004 需要端点 fixtures，但不得改动已冻结的 40 个文件、
  不得破坏 40/40 门禁计数。
- 决定：T004 的 10 个端点 fixtures 以 `IV-001…IV-010.json` 命名，放在新子
  目录 `tests/fixtures/intervals/`，与 FS 集合完全分离；沿用与 FS 相同的
  edit-list schema 与 `expected` 结构，使独立 Oracle CLI（`--fixture`
  单文件模式）与 Python 测试都能直接复用。`verify-fixtures` 只 glob
  `tests/fixtures/FS-*.json`，不受影响（T004 实测仍为 40/40）。
- 影响：无产品影响；T005+ 的 fixtures 若需新增，沿用同一子目录隔离约定。
