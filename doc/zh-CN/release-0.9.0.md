# GCA 0.9.0 发布说明

[English](https://github.com/PANZERLEADER/git-contribution-analyzer/blob/v0.9.0/doc/releases/0.9.0.md)

## 核心新增

- **可公开分享的反水分工程画像（`gca wrapped` & `gca portfolio wrapped`）**：
  - 新增确定性年度/季度工程画像契约（`schemas/wrapped/v1.json`，`wrapped-rules-v1`），仅将
    `LANDED` / `RELEASED` 计为已交付，显式剥离 `AUTHORED_ONLY` 与 `REVERTED` 水分提交，并展示
    月度交付节奏、工程难度分布与已核验成果数。
  - 原生支持 `--privacy public|strict`：`strict` 模式在纯领域层强制匿名化仓库名，并隐藏里程碑
    标题、原始 `EV-xxx` 与成果正文，让闭源/大厂内网工程师也能零顾虑公开分享。
  - 纯标准库渲染零外链 `1200×630` SVG 卡片（`--theme dark|light`）、单文件交互式 HTML 与
    Markdown，零新增第三方运行时依赖。
- **开源发版工程聚焦（`gca spotlight`）与即插即用官方 GitHub Action（`action.yml`）**：
  - 自动探测最近两个 Release Tag 区间（亦支持 `--since-tag`/`--until-tag` 或 `--since`/`--until`），
    在仓库全局聚类已交付工作簇并生成唯一 `EV-xxx` 证据链（`schemas/spotlight/v1.json`）；
    贡献者致谢严格按字母序排列，绝不包含个人排名、分数或原始邮箱。
  - 在仓库根目录提供标准 GitHub Composite Action（`action.yml`，SHA-pinned `actions/setup-python`），
    一次运行即可生成 `spotlight.{md,html,svg,json}`、写入 `$GITHUB_STEP_SUMMARY`，并支持在
    Release 触发时自动附挂 HTML/SVG 资产（`attach-to-release: "true"`）。
- **简历与周报逐条防幻觉审计官（`gca audit` & MCP `gca_audit_claims`）**：
  - 新增兼容单仓与多仓 Portfolio 的确定性逐条审计引擎（`schemas/audit/v1.json`，`claim-audit-rules-v1`），
    可对现有简历、Brag Document 或周报草稿执行红绿灯拦截，精准揪出未合入（`AUTHORED_ONLY`）/
    已回滚（`REVERTED`）证据引用、无 `outcomes.yml` 佐证的量化百分比、纯 Git 越级 `LED` 声明及
    缺失/伪造/裸 `EV-xxx` 引用；支持离线交互式 HTML（`--open`）、Markdown、JSON 与 `--strict` 退出码卡口。
  - 纯标准库只读 MCP 2.0 Server 升级至 **8 个工具**（新增 `gca_audit_claims`），并升级
    `audit-resume-claims` 内置 Prompt 引导自动执行全维度防幻觉审计。
- **跨平台 AI Agent 原生插件分发包、防幻觉基准与首屏心智聚焦**：
  - 新增面向主流生态的开箱即用分发包：`packaging/mcp/server.json`（Official MCP Registry 清单）、
    `integrations/claude-plugin/`（Claude Code 原生插件与 Skill）、`integrations/cursor/`（Cursor
    防幻觉规则与 MCP 模板）、`integrations/agent-skill/SKILL.md`（通用 Agent Skill）及
    `packaging/homebrew/git-contribution-analyzer.rb`（Homebrew Formula 模板）。
  - 新增离线可复现的防幻觉基准脚本 `scripts/benchmark_anti_hallucination.py`（5/5 = 100% 确定性拦截），
    升级 `scripts/build_public_demo.py` 在线展厅新增 Wrapped、Release Spotlight 与交互式
    `claim-audit-demo.html`；重塑双语 README 首屏（嵌入 `doc/assets/claim-audit-demo.svg` 并将进阶参考折叠收纳）。

## 兼容性与升级

- 100% 向后兼容 `0.1.0`–`0.8.1` 工作区、SQLite 迁移、`outcomes.yml`、CLI 退出码、JSON Schema
  与 MCP 2.0 契约。
- 零新增第三方运行时依赖；`gca` CLI 独立制品严守无 Qt 运行时隔离边界。

## 验证情况

- 全量核心测试与无头 GUI 测试、`wrapped` / `spotlight` / `action.yml` / `build_public_demo.py` /
  `benchmark_anti_hallucination.py` 专项测试、覆盖率门禁（核心 ≥ 80% / Application+Domain ≥ 90%）、
  `ruff`、严格 `mypy`、wheel 构建与隔离生命周期验证（`scripts/verify_wheel.py`）及发布就绪门禁
  全部通过。
