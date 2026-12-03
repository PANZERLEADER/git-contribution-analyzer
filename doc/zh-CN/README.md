# GCA 中文文档

[返回中文 README](../../README.zh-CN.md) | [English documentation](../../README.md)

本目录提供 GCA 1.2.0 核心用户文档的简体中文版本。英文文档仍是原始技术契约；中文文档与其
保持相同的 CLI、配置键、状态枚举、Schema 和安全边界。

## 快速入口

- [architecture.md](architecture.md)：分层架构、分析流水线、扩展点和故障边界。
- [data-model.md](data-model.md)：`.gca` 工作区、SQLite 表和迁移。
- [cli-reference.md](cli-reference.md)：命令、参数、Provider 和退出码。
- [installation.md](installation.md)：开发安装、wheel、pipx、standalone、升级和卸载。
- [mcp-guide.md](mcp-guide.md)：只读 MCP `stdio` Server 与 `gca install-agent` 接入指南。
- [github-actions-spotlight.md](github-actions-spotlight.md)：开箱即用开源发版 Spotlight GitHub Action 与 `gca spotlight` 指南。
- [methodology.md](methodology.md)：完成状态、工作规模、难度和简历 claim 规则。
- [privacy.md](privacy.md)：本地数据、LLM 上下文、报告分享和保留策略。
- [provider-guide.md](provider-guide.md)：HTTP、Ollama、Codex CLI、Claude CLI 配置。
- [golden-dataset.md](golden-dataset.md)：确定性规则和双轨 E2E 的黄金仓库契约。
- [release-1.2.0.md](release-1.2.0.md)：1.2.0 功能完备长期稳定收官版（14 天代码返工观察 `churn-signals-v1`、`gemini`/`gemini-cli` Provider、本地回环 HTTP MCP、成果批量与离线 Forge 快照导入、Audit 合规修订建议与全仓模块化收官）
- [release-1.1.0.md](release-1.1.0.md)：1.1.0 合并演进版（原生 Git 边界加固、MCP 2.0 注解与 13 工具 / 9 客户端安装器、核心模块化重构、`gca-gui` 多仓工作台与原生中文界面、以及协同轨迹与 Bus Factor 知识孤岛观察引擎）
- [release-1.0.0.md](release-1.0.0.md)：1.0.0 Production/Stable 正式版（纯原生 Git 索引与 SQLite 瘦身、12 工具 MCP 2.0、GUI 全能力齐平与 1.x 稳定契约）。
- [release-0.9.1.md](release-0.9.1.md)：0.9.1 GitHub Marketplace `action.yml` 描述长度校验修复与生态元数据同步。
- [release-0.9.0.md](release-0.9.0.md)：0.9.0 反水分工程画像（`gca wrapped`）、开源发版聚焦与官方 GitHub Action（`gca spotlight` + `action.yml`）及防幻觉实证基准。
- [release-0.8.1.md](release-0.8.1.md)：0.8.1 零摩擦首跑与公开发布抛光（系统语言自动探测、`uvx` MCP 接入修复、macOS arm64 产物修正与跨平台 Quick Start）。
- [release-0.8.0.md](release-0.8.0.md)：0.8.0 零摩擦首跑、MCP 2.0、Brag Document 成果簿、GUI 拉齐与 GitHub Pages 在线 Demo。
- [release-0.7.0.md](release-0.7.0.md)：0.7.0 高频周期复盘、单文件交互式 HTML 报告、只读 MCP Server 与 PyPI OIDC 分发。
- [release-0.6.1.md](release-0.6.1.md)：0.6.1 多仓并发同步、逐仓进度、邮箱统计修复与依赖安全刷新。
- [release-0.6.0.md](release-0.6.0.md)：0.6.0 多仓库组合（Portfolio）跨项目分析与自动校验。
- [release-0.5.1.md](release-0.5.1.md)：0.5.1 工作区迁移、身份合并和发布说明修复。
- [release-0.5.0.md](release-0.5.0.md)：0.5.0 observation-only 历史结构基线。
- [release-0.4.1.md](release-0.4.1.md)：0.4.1 CLI standalone 打包修复。
- [release-0.4.0.md](release-0.4.0.md)：0.4.0 跨平台桌面应用。
- [release-0.3.0.md](release-0.3.0.md)：0.3.0 周期趋势、时间口径和历史对比能力。
- [release-0.2.0.md](release-0.2.0.md)：0.2.0 新能力、兼容性和发布门禁。
- [release-0.1.0.md](release-0.1.0.md)：0.1.0 能力范围、兼容性和已知限制。

## 推荐阅读顺序

1. 初次使用：`installation.md` -> `cli-reference.md`。
2. 团队评估：`methodology.md` -> `privacy.md`。
3. 接入 LLM：`provider-guide.md` -> `architecture.md`。
4. 二次开发：`architecture.md` -> `data-model.md` -> `golden-dataset.md`。

中文文档如与程序实际输出不一致，应以当前 CLI `--help`、JSON Schema、测试和英文源文档为准，
并在同一次变更中同步修正文档。
