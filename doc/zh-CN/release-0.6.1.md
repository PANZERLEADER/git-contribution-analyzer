# GCA 0.6.1

[中文文档索引](https://github.com/PANZERLEADER/git-contribution-analyzer/blob/v0.6.1/doc/zh-CN/README.md) | [English](https://github.com/PANZERLEADER/git-contribution-analyzer/blob/v0.6.1/doc/releases/0.6.1.md)

## 修复与增强

- **修复跨仓 `commitsByEmail` 统计口径**：`gca portfolio assess` 现按完整过滤提交集（包含合并提交）
  统计各邮箱提交数，与汇总 `totals.commits` 精确一致。
- **新增多仓并发同步与逐仓进度输出**：为 `gca portfolio sync` 新增 `--concurrency <N>` 并发同步与
  `--verbose` 逐仓进度日志（输出至 `stderr`，不污染 `--json` 标准输出），并保持结果按清单顺序
  确定性输出，同时在 `GuiApplicationFacade.portfolio_sync` 透传 `concurrency` 参数。
- **传递依赖安全刷新**：全面刷新 `uv.lock` 传递依赖（`certifi`、`httpx`、`filelock`、`pygments`、
  `pyyaml`、`setuptools`、`sqlalchemy 2.1`、`alembic 1.20`、`pydantic 2.14`、`typer 0.29`、
  `anyio 4.16`、`PySide6 6.12`、`pyinstaller 6.22`），确保新构建的三平台独立制品零安全告警。

## 兼容与升级

- 与 `0.6.0` 的 `portfolio.yml` 清单、`.gca-portfolio/` 历史运行记录及全部单仓命令和 Schema
  完全向后兼容。

## 验证

- 全量核心测试、无头 GUI 测试、并发同步集成与 E2E 测试、覆盖率门禁（`>=80%` / `>=90%`）、
  `ruff`、严格 `mypy` 与发布就绪检查全部通过。
