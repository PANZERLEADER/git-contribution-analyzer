# GCA 只读证据 MCP Server 接入指南

[中文文档索引](README.md) | [English](../guides/mcp-guide.md)

GCA `1.2.0` 内置纯 Python 标准库实现的只读 **Model Context Protocol (MCP 2.0)** `stdio` 与本地回环
Streamable HTTP 服务端（`gca serve --mcp [--transport http --host 127.0.0.1 --port 8765]`），全部工具均输出
MCP `2025-03-26` 标准只读 `annotations`（`readOnlyHint: true`），
零新增第三方依赖，可直接接入 **Antigravity**、**Claude Code**、**OpenAI Codex**、**Cursor**、
**VS Code**、**Windsurf**、**Cline**、**Zed** 与 **Gemini CLI**，让 AI 编程助手在写日报、周报、
晋升材料和简历时直接调用确定性本地证据并自动拦截幻觉引用。

## 为什么将 GCA 接入 AI 助手？

- **确定性事实优先**：Agent 通过结构化工具读取 GCA 的 SQLite 索引与纯领域规则，避免直接从
  冗长 `git log` 中误算或幻觉发挥。
- **防幻觉引用闭环**：AI 生成 Markdown 草稿后，可立即调用 `gca_verify_citations` 离线核验，
  自动拦截裸写 `EV-xxx`、不存在的证据编号或未登记仓库。
- **严格只读与隐私沙箱**：
  - 启动时必须通过 `--workspace` 声明允许访问的白名单根目录，任何越权或 `../` 路径穿越都会
    被拒绝，且报错不回显宿主机绝对路径；
  - 工具输出绝不包含源代码 diff 正文、个人原始邮箱与宿主机绝对路径。

## 使用 `gca install-agent` 一键配置

默认以 `--dry-run` 预览配置片段（不修改本机文件）：

```powershell
gca install-agent --target antigravity --workspace ./my-portfolio
gca install-agent --target codex --workspace ./my-portfolio
gca install-agent --target claude --workspace ./my-portfolio
gca install-agent --target cursor --workspace ./my-portfolio
```

确认无误后加上 `--apply` 写入对应客户端配置（若原配置文件已存在，会自动先生成带时间戳的备份，
并幂等保留你原有的其他 MCP Server 配置）：

```powershell
gca install-agent --target antigravity --workspace ./my-portfolio --apply
```

如果你通过 `uvx` 或自定义可执行文件路径启动 GCA，可通过 `--command` 指定（传入 `--command uvx` 时会自动展开为 `["--from", "git-contribution-analyzer", "gca", "serve", "--mcp", ...]`）：

```bash
gca install-agent --target cursor --workspace ./my-portfolio --command uvx --apply
```

## 暴露的 13 个只读工具（全面兼容单仓与多仓）

所有工具均输出标准 MCP `2025-03-26` 只读 `annotations`（`readOnlyHint: true`、`destructiveHint: false`、`idempotentHint: true`、`openWorldHint: false`），自动识别普通单 Git 仓库或多仓 Portfolio 目录（缺省使用首个 `--workspace` 根目录），且 `person` 缺省时自动回落至本地 `git config user.email` 或唯一 Portfolio 身份：

| 工具名 | 用途 | 核心参数 |
|---|---|---|
| `gca_workspace_overview` | 自动识别单仓或多仓索引状态与健康度（无宿主机路径） | `targetDir?` |
| `gca_portfolio_status` | 查看多仓或单仓索引健康与历史运行（无宿主机路径） | `portfolioDir?`, `targetDir?` |
| `gca_portfolio_summary` | 获取跨仓或单仓确定性贡献汇总（已脱敏邮箱，区分已交付与未合并） | `portfolioDir?`, `targetDir?`, `person?`, `since?`, `until?` |
| `gca_get_evidence` | 检索单仓/多仓持久化证据摘要（`EV-xxx` 或 `<repoKey>:EV-xxx`，无源码 diff） | `targetDir?`, `evidenceId?`, `query?`, `limit?` |
| `gca_generate_recap` | 生成日报/周报/月报/季报复盘（`today`/`yesterday`/`7d`/`week`/`month`/`quarter`） | `targetDir?`, `person?`, `window?`, `since?`, `until?`, `language?` |
| `gca_generate_portfolio_resume` | 生成多仓或单仓简历草稿（带严格声明上限与证据引用） | `portfolioDir?`, `targetDir?`, `person?`, `targetRole?`, `language?`, `style?` |
| `gca_verify_citations` | 离线校验多仓 `<repoKey>:EV-xxx` 或单仓 `EV-xxx` 引用与账实一致性 | `portfolioDir?`, `targetDir?`, `markdownText`, `runId?` |
| `gca_audit_claims` | 逐条审计简历/周报草稿，拦截未合入、已回滚、无核验数字与越级 `LED` 声明 | `portfolioDir?`, `targetDir?`, `markdownText`, `person?`, `language?` |
| `gca_list_outcomes` | 只读列出本地已核验 `outcomes.yml`（`OUT-xxx`）成果记录（无宿主机绝对路径） | `portfolioDir?`, `targetDir?` |
| `gca_generate_brag` | 生成单仓或多仓年度/季度 Brag Document 成果簿（合并 Git 证据与 `outcomes.yml`） | `portfolioDir?`, `targetDir?`, `person?`, `year?`, `quarter?`, `since?`, `until?`, `language?` |
| `gca_generate_wrapped` | 生成反水分 Engineering Wrapped 工程画像（支持 `public`/`strict` 隐私与内联 SVG） | `portfolioDir?`, `targetDir?`, `person?`, `year?`, `quarter?`, `privacy?`, `theme?`, `includeSvg?`, `language?` |
| `gca_generate_spotlight` | 生成开源发版工程聚焦（自动解析最近两 Tag、字母序零排名致谢、可选内联 SVG） | `targetDir?`, `sinceTag?`, `untilTag?`, `since?`, `until?`, `branch?`, `maxHighlights?`, `theme?`, `includeSvg?`, `language?` |
| `gca_get_insights` | 输出纯观察的协同署名轨迹（`Co-authored-by`/AI）与模块级 Bus Factor / 知识孤岛（零排名、零邮箱） | `targetDir?`, `since?`, `until?`, `maxModules?`, `language?` |

## 内置 MCP Prompts 与只读 Resources（`0.8.0`）

- **Prompts（`prompts/list`、`prompts/get`）**：
  - `standup-recap`：每日站会/日报工作流（区分已合入与待合入项）；
  - `weekly-report`：7 日工程周报与 `outcomes.yml` 沉淀建议；
  - `brag-doc`：季度/年度个人成果簿（Brag Document）整理模板；
  - `audit-resume-claims`：强制调用 `gca_verify_citations` 核验简历草稿。
- **Resources（`resources/list`、`resources/read`）**：
  - `gca://workspace/overview`：已授权工作区脱敏只读清单（绝不暴露本机路径）；
  - `gca://workspace/outcomes-template`：含 `evidenceIds` 与 `tags` 的标准 `outcomes.yml` 模板。

## 手动配置示例

### Antigravity / Claude Code / Cursor（JSON）

```json
{
  "mcpServers": {
    "gca": {
      "command": "gca",
      "args": ["serve", "--mcp", "--workspace", "./my-portfolio"]
    }
  }
}
```

### OpenAI Codex（TOML）

```toml
[mcp_servers.gca]
command = "gca"
args = ["serve", "--mcp", "--workspace", "./my-portfolio"]
```

## PyPI Trusted Publishing（维护者启用说明）

`.github/workflows/release.yml` 已内置基于 GitHub OIDC 的 `publish-pypi` Job：

1. 在 PyPI 后台为 `git-contribution-analyzer` 绑定 Trusted Publisher（仓库 `PANZERLEADER/git-contribution-analyzer`，工作流 `release.yml`，环境名 `pypi`）。
2. 在 GitHub 仓库 Settings -> Variables 中添加 `ENABLE_PYPI_PUBLISH=true`。
3. 推送 `v*` 标签后，在三平台制品与 GitHub Release 发布成功后自动上传 wheel 与 sdist 至 PyPI。
