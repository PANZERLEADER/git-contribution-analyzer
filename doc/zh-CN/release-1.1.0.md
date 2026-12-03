# GCA 1.1.0 发布说明

[English](https://github.com/PANZERLEADER/git-contribution-analyzer/blob/v1.1.0/doc/releases/1.1.0.md)

GCA **1.1.0** 在严守 `1.x` 语义化兼容契约、零新增运行时依赖与零 SQLite 破坏性迁移的前提下，整合了原生 Git 边界加固、MCP 2.0 生态补强、核心大文件模块化重构、桌面端多仓 Portfolio 工作台与原生中文界面，以及全新的纯确定性协作与知识分布观察引擎。

## 核心新增与改进

- **原生 Git 稳健性与浅克隆诊断加固**：
  - `NativeGitHistory.list_refs()` 对指向 `blob`/`tree` 等非 commit 对象的标签与引用改为安全跳过并输出透明警告，避免真实异构仓库索引中断。
  - 远端引用发现扩展至全量 `refs/remotes/`（支持 `upstream` 等自定义远端），并在 detached HEAD 分支探测中保留 `origin` 优先回退策略。
  - 新增显式浅克隆检测（`git rev-parse --is-shallow-repository`），在 `gca doctor`、`gca status --json` 警告、`gca index`/`sync` 及观察报告 `gaps` 中给出明确提示。
- **MCP 2.0 工具注解、13 个只读工具与 9 客户端安装器**：
  - 全部只读 MCP 工具在 `tools/list` 中标准输出 MCP `2025-03-26` `annotations`（`readOnlyHint: true`、`destructiveHint: false`、`idempotentHint: true`、`openWorldHint: false`）。
  - 新增只读工具 `gca_get_insights`，MCP 2.0 工具总数扩展至 **13 个**。
  - `gca install-agent` 从 4 个扩展至 **9 个主流 AI Coding Agent 客户端**：`antigravity`、`codex`、`claude`、`cursor`、`vscode`、`windsurf`、`cline`、`zed` 与 `gemini-cli`。
  - 在 `.github/workflows/release.yml` 中自动化同步正式 `v1.x.y` 发版时的 `v1` 浮动 GitHub Action 标签。
- **`gca-gui` 桌面端多仓 Portfolio 工作台与原生中英文实时切换**：
  - 将已就绪的 `GuiApplicationFacade` Portfolio 能力完整接通至 `GuiController` 与全新 **Portfolio（多仓组合）** 页面（`gui/qml/pages/PortfolioPage.qml`），支持打开 `portfolio.yml` 目录、并发同步、跨仓评估、生成跨仓简历、引用校验与离线 HTML 预览。
  - 在设置页新增 **简体中文 (`zh-CN`) / English (`en-US`) / 跟随系统 (`auto`)** 实时切换能力，基于零外部编译依赖的 `adapters/gui/i18n.py` 持久化保存并即时生效。
- **零迁移、纯观察的工程协作与知识孤岛引擎（`gca insights`）**：
  - 新增纯领域规则 `collaboration-signals-v1`（基于既有 `commits.body` 解析 `Co-authored-by`、`Assisted-by`、`Reviewed-by`、`Signed-off-by` 与确定性 AI Coding Agent 署名分布）与 `ownership-signals-v1`（仓库与模块级 Bus Factor 及知识孤岛识别）。
  - 提供版本化契约 `schemas/insights/v1.json`、`gca insights` 命令（支持 Markdown / JSON / 离线交互式 HTML）及只读 MCP 工具 `gca_get_insights`，严守 `observationOnly: true`、`automaticDifficultyPromotion: false`，绝不输出个人排行榜或原始邮箱。
- **五大核心单体模块平滑拆分**：
  - 完成 `html_report.py`（拆分为 `adapters/reporting/html/`）、`adapters/mcp/tools.py`（拆离 `sandbox.py` 与 `sanitizers.py`）、`cli/app.py`（拆离 `experience_commands.py`）、`adapters/gui/controller.py`（拆离 `controller_helpers.py` 与 `i18n.py`）以及 `Main.qml`（拆分为 `gui/qml/pages/*.qml`）的模块化重构，保持对外导入与行为 100% 兼容。

## 兼容性与升级

- 100% 向后兼容 `0.1.0`–`1.0.0` 工作区、SQLite 数据表（无需迁移或重建索引）、`outcomes.yml`、CLI 退出码、JSON Schema 与 MCP 2.0 客户端。

## 验证情况

- `ruff`、`mypy --strict`（`199` 个源文件）、核心与无头 Qt/QML GUI 测试、发布就绪与清单/Homebrew 一致性门禁及隔离环境 wheel 验证全部通过。
