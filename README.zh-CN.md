# Git 贡献分析器

[![PyPI version](https://img.shields.io/pypi/v/git-contribution-analyzer.svg)](https://pypi.org/project/git-contribution-analyzer/)
[![Python versions](https://img.shields.io/pypi/pyversions/git-contribution-analyzer.svg)](https://pypi.org/project/git-contribution-analyzer/)
[![CI](https://github.com/PANZERLEADER/git-contribution-analyzer/actions/workflows/ci.yml/badge.svg)](https://github.com/PANZERLEADER/git-contribution-analyzer/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)
[![Glama MCP Server](https://glama.ai/mcp/servers/PANZERLEADER/git-contribution-analyzer/badges/score.svg)](https://glama.ai/mcp/servers/PANZERLEADER/git-contribution-analyzer)

[English](README.md) | [在线交互式 HTML Demo](https://panzerleader.github.io/git-contribution-analyzer/) | [安装指南](doc/zh-CN/installation.md) | [MCP 2.0 指南](doc/zh-CN/mcp-guide.md) | [开源发版 Action](doc/zh-CN/github-actions-spotlight.md) | [版本发布](https://github.com/PANZERLEADER/git-contribution-analyzer/releases)

![GCA 1.2.0 架构与核心能力总览](doc/assets/gca-overview-card.svg)

**归开发者自己所有的本地 Git 记忆引擎与防幻觉只读 MCP Server** —— 绝不做管理层代码量监工大盘或提交排行榜。GCA 将可重复验证的 Git 确定性事实（`LANDED`/`RELEASED` vs `AUTHORED_ONLY`/`REVERTED`）与可选的大模型表达严格隔离，让你的周报、可公开分享的反水分工程画像卡片、年度 Brag 成果簿、简历与开源发版说明 100% 有据可查。

GCA **1.2.0** 功能完备长期稳定版整合了原生 Git 异构仓库边界加固、支持 `stdio` 与本地回环 HTTP 传输的 **13 工具只读 MCP 2.0** 及 **9 客户端 `install-agent`**、`gca-gui` **多仓 Portfolio 工作台与原生中英文实时切换**、**8 大内置 LLM Provider**（新增原生 `gemini` 与 `gemini-cli`）、成果批量与离线 Forge 快照导入（`gca outcome init|import|import-forge`）、防幻觉合规修订草稿（`gca audit --suggest`），以及零迁移、纯观察的 **协同轨迹、Bus Factor 与 14 天短期返工率洞察（`gca insights`）**：

- **10 秒零摩擦首跑（`gca recap --open`）**：在任意 Git 仓库内零配置执行 —— 自动读本地 `git config user.email`、自动增量索引 `.gca/`，严格区分 `LANDED+RELEASED` 与 `AUTHORED_ONLY`，一键打开零外链交互式 HTML。
- **反水分工程画像卡片（`gca wrapped` & `gca portfolio wrapped`）**：一键生成 `1200×630` 零外链 SVG 卡片（`dark`/`light` 双主题）、交互式 HTML 与 Markdown，展示真实月度交付节奏与高复杂度攻关（显式剔除未合入/回滚水分）；提供 `--privacy strict` 严格匿名模式，闭源/大厂内网工程师也能零顾虑公开分享。
- **开箱即用开源发版聚焦（`gca spotlight` + 根目录 `action.yml`）**：5 行配置接入官方 Composite GitHub Action，自动对比最近两个 Release Tag，生成带 `EV-xxx` 溯源的里程碑摘要、SVG 卡片与离线 HTML，并**按字母序致谢贡献者（绝不排名）**。
- **纯标准库只读 MCP 2.0、声明审计与协作洞察（`gca audit`、`gca insights`、`gca serve --mcp`、`gca outcome`、`gca brag`）**：逐条审计现有简历/周报草稿（`gca audit --file resume.md --open`），零迁移输出纯观察的 `Co-authored-by`/AI 协同轨迹与模块 Bus Factor 知识孤岛（`gca insights --open`），暴露 **13 个带 MCP `2025-03-26` 只读 `annotations` 的白名单沙箱工具**（覆盖复盘、简历、逐条审计、成果簿、Brag、Wrapped、Spotlight 与协作洞察）、4 个内置 Prompts、2 个脱敏 Resources，并提供 Claude Code（`integrations/claude-plugin/`）、Cursor（`integrations/cursor/`）与通用 Agent Skill（`integrations/agent-skill/`）开箱即用插件包 —— 零新增第三方依赖，不泄露源码 diff 与邮箱。

![GCA 防幻觉简历与周报审计实况对比](doc/assets/claim-audit-demo.svg)

[在线 Demo 展厅](https://panzerleader.github.io/git-contribution-analyzer/) |
[MCP 2.0 指南](doc/zh-CN/mcp-guide.md) |
[开源项目 Spotlight Action](doc/zh-CN/github-actions-spotlight.md) |
[防幻觉实证基准脚本](scripts/benchmark_anti_hallucination.py) |
[参与贡献](CONTRIBUTING.md) | [安全](SECURITY.md) |
[行为准则](CODE_OF_CONDUCT.md)

## 为什么选 GCA，而不是直接把 `git log` 丢给大模型？

| 维度 | 直接用大模型读 `git log` | GCA (`1.2.0`) |
|---|---|---|
| 已交付 vs 未合并分支 | 容易混为一谈 | 严格区分 `LANDED+RELEASED` 与 `AUTHORED_ONLY` |
| 回滚提交与合并噪音 | 易误算为已上线成果 | `REVERTED` 归入返工隔离；Patch-ID 自动去重 |
| 多仓库、多邮箱统计 | 易遗漏或重复计数 | 确定性身份归一与 `<repoKey>:EV-xxx` 命名空间 |
| 夸大职责与编造指标 | 高频幻觉风险 | 声明上限（纯 Git 绝不解锁 `LED`）+ 签名 `outcomes.yml` + `gca_verify_citations` |
| 隐私与公开分享 | 易泄露源码与邮箱 | 全本地 SQLite、零外链 HTML/SVG、`--privacy strict` 强匿名脱敏 |

![GCA 防幻觉确定性证据管线](doc/assets/anti-hallucination-flow.svg)

## 10 秒零摩擦上手

全平台（macOS / Linux / Windows）直接复制执行，默认输出语言会自动跟随系统 locale（也可通过 `--language zh-CN` / `--language en-US` 或 `GCA_LANGUAGE` 显式指定）：

```bash
# 在任意本地 Git 仓库直接体验（自动读 git user.email、自动索引 .gca 并打开交互式 HTML）
uvx --from git-contribution-analyzer gca recap --open

# 或通过 pipx 全局安装
pipx install git-contribution-analyzer
gca recap --window today
gca recap --window 7d --open

# 随手记录一条绑定 Git 证据的真实线上收益，年底一键生成 Brag Document
gca outcome add --text "结账接口 P95 延迟从 420ms 降至 180ms" --source "benchmark-2026.md" --verified-by "tech-lead" --evidence EV-001
gca brag --year 2026 --open

# 一键导出可公开分享的反水分工程画像卡片（支持 public 公开版与 strict 闭源匿名版）
gca wrapped --year 2026 --format svg --output wrapped.svg
gca wrapped --year 2026 --privacy strict --format svg --output wrapped-private.svg

# 逐条审计现有简历或周报草稿（揪出未合入/已回滚、无佐证数字、越级 LED 与伪造 EV-xxx）
gca audit . --file resume.md --open

# 一键生成开源发版工程聚焦与字母序贡献致谢（零排名，亦可直接通过 action.yml 集成 CI）
gca spotlight . --open

# 一键观察协同署名轨迹（Co-authored-by / AI）与模块 Bus Factor 知识孤岛（纯观察、零迁移）
gca insights . --open

# 预览或一键写入 9 大主流 AI Coding Agent 的只读 MCP 2.0 配置
gca install-agent --target antigravity --workspace .
gca install-agent --target antigravity --workspace . --apply

# 本地一键生成全套脱敏交互式 HTML 与 Markdown Demo 展厅
python scripts/build_public_demo.py --output dist/public-demo --language zh-CN
```

## AI Coding Agent 原生插件与生态分发

- **一键写入 MCP 2.0 配置（9 客户端）**：`gca install-agent --target <antigravity|claude|codex|cursor|vscode|windsurf|cline|zed|gemini-cli> --workspace . --apply`
- **Claude Code 原生插件包**：[`integrations/claude-plugin/`](integrations/claude-plugin/.claude-plugin/plugin.json)（内置 `.mcp.json` + `gca-memory` Skill）
- **Cursor 防幻觉规则与 MCP 模板**：[`integrations/cursor/`](integrations/cursor/.cursor/rules/gca-anti-hallucination.mdc)
- **跨平台 Agent Skill**：[`integrations/agent-skill/SKILL.md`](integrations/agent-skill/SKILL.md)
- **Official MCP Registry 清单**：[`packaging/mcp/server.json`](packaging/mcp/server.json) 与 [MCP 注册表元数据](doc/guides/mcp-registry-listing.md)
- **Homebrew Formula 模板**：[`packaging/homebrew/git-contribution-analyzer.rb`](packaging/homebrew/git-contribution-analyzer.rb)

GCA 不根据提交数或代码行数推断员工价值、工时、绩效等级、薪酬或晋升建议。用户可显式启用
基于公开规则的多维排名，并通过权重配置生成 cohort 内可审计总分。

## 安装与开发

开发环境安装：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\gca.exe --help
```

安装并启动可选桌面应用：

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev,gui]"
.\.venv\Scripts\gca-gui.exe
```

如需在当前仓库使用符号检索、变更影响分析和架构可视化，请参阅
[CodeGraph 与 Understand-Anything 指南](doc/zh-CN/code-intelligence.md)。

也可以从 [GitHub Releases](https://github.com/PANZERLEADER/git-contribution-analyzer/releases)
安装 wheel，或下载 Windows、Linux、macOS standalone 制品。详细步骤见
[中文安装指南](doc/zh-CN/installation.md)。

<details>
<summary><strong>展开查看进阶能力与完整 CLI 参考（索引、多仓 Portfolio、历史结构观察、团队评估与 LLM Provider）</strong></summary>

## 常用 CLI

```powershell
# 初始化仓库本地工作区并建立首个 Git 索引。
gca init D:\path\to\repository

# 重建确定性索引，或增量同步新提交和变化的 ref。
gca index D:\path\to\repository --json
gca sync D:\path\to\repository --json

# 查看规范化身份并确认别名映射。
gca identities list D:\path\to\repository --json
gca identities map D:\path\to\repository `
  --name "Old Name" `
  --email "old@example.com" `
  --person-name "Canonical Name" `
  --person-email "canonical@example.com" `
  --json

# 检查工作区、索引和数据库健康状态。
gca status D:\path\to\repository --json
gca doctor D:\path\to\repository --json

# 构建并查看仅用于观察的历史结构基线。
gca structural rebuild D:\path\to\repository `
  --cutoff 2026-07-01T00:00:00Z `
  --time-strategy lifetime --json
gca structural status D:\path\to\repository --json
gca structural show D:\path\to\repository --baseline <baseline-id> --json
gca structural prune D:\path\to\repository --keep 8 --yes --json

# 对一个已确认人员执行不使用 LLM 的确定性贡献分析。
gca analyze D:\path\to\repository `
  --person alice@example.com `
  --since 2026-01-01 `
  --until 2026-06-30 `
  --no-llm `
  --json

# 分析索引中的全部 Git 身份。
gca analyze D:\path\to\repository --all --no-llm --json

# 评估已完成工作量和确定性工程难度。
gca assess D:\path\to\repository `
  --person alice@example.com `
  --person bob@example.com `
  --since 2026-01-01 `
  --no-llm `
  --json
gca assess D:\path\to\repository --all `
  --exclude-person ci@example.com `
  --no-llm --json

# 按自然月生成周期趋势；也可使用 week 或 quarter。
gca assess D:\path\to\repository --all `
  --since 2025-01-01 --until 2026-12-31 `
  --period month --time-basis landed --no-llm --json

# 对比两个历史工作评估 run。
gca runs compare <base-run-id> <target-run-id> D:\path\to\repository --json

# 为一个已确认人员生成有 Evidence 引用的简历候选内容。
gca resume D:\path\to\repository `
  --person alice@example.com `
  --target-role "Senior Backend Engineer" `
  --language zh-CN `
  --style concise `
  --max-bullets 6 `
  --no-llm `
  --json

# 查看和测试内置 Provider。
gca providers list D:\path\to\repository --json
gca providers test D:\path\to\repository --json

# 查看持久化分析运行并重新生成报告。
gca runs list D:\path\to\repository --json
gca runs show <run-id> D:\path\to\repository --json
gca report D:\path\to\repository --run latest --format markdown
gca report D:\path\to\repository --run latest --format json --output report.json

# 只删除仓库本地的 .gca 工作区。
gca uninit D:\path\to\repository --yes

# 多仓库组合分析、周期复盘与离线交互式 HTML 导出。
gca portfolio init D:\path\to\portfolio --scan-root D:\path\to\repos --group core --json
gca portfolio status D:\path\to\portfolio --json
gca portfolio sync D:\path\to\portfolio --concurrency 4 --verbose --json
gca portfolio assess D:\path\to\portfolio --person alice@example.com --no-llm --format html --output summary.html --json
gca portfolio resume D:\path\to\portfolio --person alice@example.com --target-role "Backend Engineer" --no-llm --format html --output resume.html --json
gca portfolio recap D:\path\to\portfolio --person alice@example.com --window 7d --format html --output recap.html --json
gca portfolio verify D:\path\to\portfolio --run latest --resume-file resume.md --json

# 启动受白名单目录约束的只读 stdio MCP Server。
gca serve --mcp --workspace D:\path\to\portfolio
```

完整参数、退出码和命令组合见 [中文 CLI 参考](doc/zh-CN/cli-reference.md)。

## 历史结构观察

`gca structural rebuild` 使用本地已索引 Git 历史，在严格排除 cutoff 当期提交后，物化文件变更
频率和重复共同变更关系。Baseline ID 包含仓库、分支、范围、cutoff 和带版本规则配置。所有非零
occurrence 都会保留，使低频边在后续同步后能够跨过候选阈值。时间视图支持 lifetime、rolling-window
和 dual-window；coupling 同时报告条件比例、Jaccard 和 hub penalty，不能把共享工具文件直接解释为
依赖关系。

该能力当前是 observation-only：不会修改 `difficulty-rules-v1`、工作量、交付、排名、简历或 LLM
上下文。新工作区默认使用 `.gca/config.yml` 中保守的 `community-baseline-v1`，并固定关闭自动
difficulty 提升。该配置无需项目专属人工审核即可用于结构观察；只有未来要让结构信号自动改变个人
difficulty 时，才需要经验校准和仓库互斥 holdout。实现只使用本地 Git 与 SQLite，不依赖 Forge API
或 Hercules runtime。桌面端“Structure”页面提供相同的 status、rebuild、show 和 prune 操作。

```yaml
structural:
  profile: community-baseline-v1
  timeStrategy: DUAL_WINDOW
  minimumBaselineCommits: 50
  hotspotPercentile: 0.95
  minimumCoChangeCount: 3
  minimumSubsetRatio: 0.8
  minimumJaccard: 0.3
  minimumHubPenalty: 0.5
  maximumContextPaths: 100
  rollingWindowDays: 365
  automaticDifficultyPromotion: false
```

## 数据和索引边界

GCA 索引 ref、提交、父子关系、文件变更、身份、稳定 patch ID、目标分支可达性、发布 tag、
cherry-pick 和 revert。索引存储在被分析仓库的 `.gca/` 目录，并通过
`.git/info/exclude` 在本地忽略。GCA 不修改源码、提交或 Git 历史。

确定性分析不依赖 LLM。每个分析运行会持久化参数、Git 基线、规则版本、Contribution Item、
能力评估、Evidence 和带版本的报告 JSON。相同 Snapshot 与规则版本应得到相同确定性结论。

## LLM Provider

LLM 默认关闭。在被分析仓库的 `.gca/config.yml` 中启用：

```yaml
llm:
  enabled: true
  provider: openai-compatible
  model: gpt-4.1-mini
  baseUrl: https://api.openai.com/v1
  apiKeyEnv: GCA_LLM_API_KEY
  timeoutSeconds: 30.0
  maxRetries: 2
  allowFallbackToRules: true
```

密钥值必须通过仓库外部的环境变量提供，不得写入 `.gca/config.yml`。GCA 支持：

- `mock`
- `openai-compatible`
- `anthropic`
- `ollama`
- `codex-cli`
- `claude-cli`

`codex-cli` 和 `claude-cli` 可以复用目标机器上已有的认证状态和模型网关配置。命令 Provider
在独立临时目录中运行，GCA 只通过标准输入传递最小化语义任务，不向模型开放仓库源码、工具、
MCP、Chrome 或会话持久化能力。

LLM 只能解释或改写白名单内的确定性结论，不能修改完成状态、规模、难度、Evidence 或提高简历
claim strength 上限。Provider 失败时，可按配置保留确定性结果并标记为 `PARTIAL`。

详细配置见 [中文 LLM Provider 指南](doc/zh-CN/provider-guide.md)。

## 交付状态语义

- `AUTHORED_ONLY`：提交已索引，但无法从配置的目标分支到达。
- `LANDED`：提交可以从目标分支到达。
- `RELEASED`：提交可以从目标分支到达，且存在对应发布 tag。
- `REVERTED`：已落地或发布的提交存在已落地的 revert 提交。
- 相同稳定 patch ID 会关联 cherry-pick 来源与交付结果，但不会重复计算工作量。

身份只通过精确邮箱、`.mailmap` 和人工映射确定。名称模糊匹配不会自动合并；有歧义时必须使用
`gca identities map` 确认。

## 确定性贡献分析

`gca analyze` 可以分析一个已确认 Person，也可以通过 `--all --no-llm` 分析全部索引身份。
项目报告会保留未确认身份并输出警告，不会静默合并或排除。

个人报告和项目报告均包含独立的技术总结与业务总结：

- 技术维度：模块、变更类型、交付信号和有证据支持的能力标签。
- 业务维度：从 conventional commit scope、issue key 和模块聚类推断的工作领域。

业务维度只表示工作涉及的领域，不证明收入、客户价值、业务所有权或个人绩效。

## 工作量与难度评估

`gca assess` 将活动区分为已完成、待交付、返工和集成工作。工作规模使用
`SMALL`、`MEDIUM`、`LARGE`、`XLARGE`；工程难度使用 `ROUTINE`、`STANDARD`、
`COMPLEX`、`HIGH_RISK`。规模与难度是两个独立维度。

Merge diff、重复 patch、生成目录、vendor/build 输出、lockfile 和二进制行数不会产生重复工作量。
难度由数据迁移、分布式一致性、兼容性、影响范围、关键领域和交付负担等信号决定，原始代码行数
不能单独提高难度。

报告包含 Evidence ID、规则版本、置信度和 gaps。可重复 `--rank-by` 启用 workload、difficulty、
delivery 的 dense ranking；只有提供 `--ranking-config` YAML 时才生成 cohort-max 归一化权重总分。
这些值用于结构化复盘，不代表员工价值、工时、绩效等级、薪酬或晋升建议。持久化 v2 run 可通过
`gca report --format csv` 导出，默认不包含邮箱，只有 `--include-email` 会显式加入。

`--time-basis` 支持 `authored`、`committed`、`merged`、`landed`、`released`。其中
`landed` 使用目标分支 first-parent 集成点，`merged` 只统计 merge commit 引入的工作，
`released` 使用 tag creatordate。`--period week|month|quarter` 要求同时提供 `--since` 和
`--until`，生成持久化周期序列、环比，以及范围内存在上年对应周期时的同比。自然周从周一开始；
不完整首尾周期会明确标记。`--since/--until` 未带 `Z` 或偏移时按运行机器的系统时区解释，
显式 `Z`、`+08:00` 等偏移保持优先；自然周期也按该系统本地日历切分。索引和 SQLite 查询参数
仍在内部统一为 UTC。升级到此版本后应执行一次 `gca index`，将旧索引时间统一重建为 UTC。

## 简历生成

`gca resume` 只接受已确认 Person，默认选择 `LANDED` 和 `RELEASED` 工作。每个项目总结和
经历 bullet 都引用 Contribution Item 与 Evidence ID。责任强度只有：

- `CONTRIBUTED`
- `IMPLEMENTED`
- `LED`

仅有 Git 证据时不能得到 `LED`。百分比、收入、用户增长、线上性能等结果数字必须引用经过人工
确认的 verified outcome YAML；否则会被拒绝。简历报告不会包含邮箱、其他人员、团队排名或内部
难度比较。

</details>

## 质量检查

```powershell
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy src
.\.venv\Scripts\python.exe -m pytest --cov=git_contribution_analyzer
.\.venv\Scripts\python.exe -m build
```

## 中文文档

- [CodeGraph 与 Understand-Anything](doc/zh-CN/code-intelligence.md)

- [中文文档索引](doc/zh-CN/README.md)
- [架构](doc/zh-CN/architecture.md)
- [数据模型与迁移](doc/zh-CN/data-model.md)
- [CLI 参考](doc/zh-CN/cli-reference.md)
- [安装、升级与卸载](doc/zh-CN/installation.md)
- [只读 MCP Server 接入指南](doc/zh-CN/mcp-guide.md)
- [工作评估与简历方法论](doc/zh-CN/methodology.md)
- [隐私与数据边界](doc/zh-CN/privacy.md)
- [LLM Provider 指南](doc/zh-CN/provider-guide.md)
- [黄金数据集](doc/zh-CN/golden-dataset.md)
- [开源项目 Spotlight GitHub Actions 模板](doc/zh-CN/github-actions-spotlight.md)
- [1.2.0 发布说明](doc/zh-CN/release-1.2.0.md)
- [1.1.0 发布说明](doc/zh-CN/release-1.1.0.md)
- [1.0.0 发布说明](doc/zh-CN/release-1.0.0.md)
- [0.9.1 发布说明](doc/zh-CN/release-0.9.1.md)
- [0.9.0 发布说明](doc/zh-CN/release-0.9.0.md)
- [0.8.1 发布说明](doc/zh-CN/release-0.8.1.md)
- [0.8.0 发布说明](doc/zh-CN/release-0.8.0.md)
- [0.7.0 发布说明](doc/zh-CN/release-0.7.0.md)
- [0.6.1 发布说明](doc/zh-CN/release-0.6.1.md)
- [0.6.0 发布说明](doc/zh-CN/release-0.6.0.md)
- [0.5.1 发布说明](doc/zh-CN/release-0.5.1.md)
- [0.5.0 发布说明](doc/zh-CN/release-0.5.0.md)
- [0.4.1 发布说明](doc/zh-CN/release-0.4.1.md)
- [0.4.0 发布说明](doc/zh-CN/release-0.4.0.md)
- [0.3.0 发布说明](doc/zh-CN/release-0.3.0.md)
- [0.2.0 发布说明](doc/zh-CN/release-0.2.0.md)
- [0.1.0 发布说明](doc/zh-CN/release-0.1.0.md)

英文文档仍作为原始技术契约保留。中文文档翻译命令、边界和方法论，不改变程序行为。
