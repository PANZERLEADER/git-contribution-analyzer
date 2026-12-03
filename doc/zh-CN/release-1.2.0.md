# GCA 1.2.0 发布说明

[English](https://github.com/PANZERLEADER/git-contribution-analyzer/blob/v1.2.0/doc/releases/1.2.0.md)

GCA **1.2.0** 是 Git Contribution Analyzer 的**功能完备、长期稳定收官里程碑** —— 在严守 `1.x` 向后兼容契约、零新增运行时依赖与零 SQLite 破坏性迁移的前提下，补齐了确定性工程观察拼图、主流 LLM Provider 版图、成果导入与审计修订闭环、本地回环 HTTP MCP 传输，以及全仓核心模块化治理。

## 核心新增与改进

- **代码短期返工与稳定交付率观察（`churn-signals-v1` 与 `schemas/insights/v2.json`）**：
  - 在 `gca insights` 与 `gca_get_insights` 中新增基于已有 SQLite 索引零迁移计算的 14 天短期返工率、稳定交付率及热点返工文件路径观察，严守 `observationOnly: true` 与 `automaticDifficultyPromotion: false`。
  - 保留 `schemas/insights/v1.json` 原样不变，通过 `schemas/insights/v2.json` 增量演进契约。
- **补齐 Google Gemini Provider 家族（`gemini` + `gemini-cli`）**：
  - 新增原生 `gemini` REST API Provider（密钥仅通过 `x-goog-api-key` 请求头传递，绝不写入 URL 或配置文件）与隔离临时目录运行的 `gemini-cli` 命令 Provider，内置 Provider 增至 8 个（完整覆盖 OpenAI、Anthropic、Google Gemini、Ollama 与三大主流 Agent CLI）。
- **纯标准库本地回环 MCP Streamable HTTP 传输**：
  - `gca serve --mcp` 新增 `--transport stdio|http`（默认 `stdio`）、`--host`（强制限定回环地址 `127.0.0.1`/`localhost`/`::1`，拒绝非回环网卡监听）与 `--port`，提供 `POST /mcp` 与 `GET /health`，共享白名单沙箱与 13 个带只读 `annotations` 工具。
- **成果簿批量闭环、离线 Forge 快照与 Audit 合规修订草稿**：
  - 新增 `gca outcome init`（生成规范 `outcomes.yml` 模板）、`gca outcome import`（支持 Markdown 列表与 YAML 批量幂等导入并可选离线校验 `EV-xxx`）以及 `gca outcome import-forge`（严格零联网离线导入本地导出的 GitHub/GitLab PR Review 与 Release JSON 快照）。
  - 新增纯确定性 `gca audit --suggest` 与 MCP `gca_audit_claims(includeSuggestions=true)`，针对被拦截或警告条目自动生成降级合规改写建议草稿，完全兼容 `schemas/audit/v1.json`。
- **全仓核心模块化收官**：
  - 彻底拆分剩余五大核心单体（`adapters/gui/controller.py`、`cli/experience_commands.py`、`cli/app.py`、`adapters/storage/sqlite/structural_baseline.py`、`adapters/mcp/tools.py`），全仓消除所有千行级巨型单体文件，对外 API 与 CLI 100% 兼容。

## 兼容性与升级

- 100% 向后兼容 `0.1.0`–`1.1.0` 工作区、SQLite 表结构（无需迁移或重建索引）、`outcomes.yml`、CLI 退出码、JSON Schema 与 MCP 2.0 客户端。

## 验证情况

- `ruff`、`mypy --strict`（`212` 个源文件）、核心与无头 Qt/QML GUI 测试、发布就绪与清单/Homebrew/SVG 防漂移门禁及隔离环境 wheel 校验全部通过。
