# GCA 0.9.1 发布说明

[English](https://github.com/PANZERLEADER/git-contribution-analyzer/blob/v0.9.1/doc/releases/0.9.1.md)

## 核心新增

- **修复根目录 `action.yml` 的 GitHub Marketplace 上架校验**：
  - 将根目录 `action.yml` 顶层 `description` 精简至 112 字符（满足 GitHub Marketplace
    `< 125` 字符的硬性校验上限），支持从此版本直接将 **GCA Release Engineering Spotlight**
    正式上架至 GitHub Marketplace。
  - 在 `tests/integration/test_wrapped_and_spotlight_cli.py` 新增 `< 125` 字符自动化断言，
    防止后续演进再次超长。
- **同步生态分发元数据**：
  - 同步更新 `packaging/mcp/server.json` 与
    `integrations/claude-plugin/.claude-plugin/plugin.json` 版本号至 `0.9.1`，并在
    `doc/guides/launch-articles-0.9.0.md` 补齐 5/5 防幻觉基准实测数据表。

## 兼容性与升级

- 100% 向后兼容 `0.1.0`–`0.9.0` 工作区、SQLite 迁移、`outcomes.yml`、CLI 退出码、JSON Schema
  与 MCP 2.0 契约。

## 验证情况

- `ruff`、严格 `mypy`、发布就绪门禁、双语文档校验、CLI 生命周期、MCP/插件清单及 `action.yml`
  Marketplace 长度校验测试全部通过。
