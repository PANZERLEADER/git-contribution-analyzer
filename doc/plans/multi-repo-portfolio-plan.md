# 实施计划：GCA 0.6.0 多仓库组合（Portfolio）跨项目贡献分析

## 1. 基本信息

| 项目 | 内容 |
|---|---|
| 功能名称 | 多仓库组合（Portfolio）发现、统一身份归一、联邦聚合摘要与跨项目简历合成 |
| 目标版本 | `0.6.0` |
| 影响模块 | Domain、Application、Adapters（Workspace/Reporting/LLM/GUI）、CLI、Schemas、测试与中英双语文档 |
| 技术栈 | Python 3.12+、Typer、Pydantic 2、SQLAlchemy 2、SQLite、PySide6/QML、pytest、jsonschema |
| 相关提案 | `doc/proposals/multi-repo-portfolio-proposals.md`（方案二：声明式清单 + 联邦聚合） |
| 实施方法 | 分阶段 RED -> GREEN -> IMPROVE，严守四层单向依赖与单仓零回归 |
| 计划状态 | 提案与计划已定稿，待启动 Phase 0 |

## 2. 架构边界与不变量检查表

每个阶段实施前必须核对以下红线：

1. **依赖方向**：`cli` / `adapters/gui` -> `application` -> `domain` -> `application/ports` -> `adapters`。Domain 聚合逻辑绝不直接读写文件系统、Git 或 SQLite；Application 与 Domain 绝不导入 `PySide6`。
2. **单仓零破坏**：不修改既有 `analysis/v1`、`work-assessment/v1|v2`、`resume/v1`、`status/v1|v2`、`structural-baseline/v1` Schema 与既有单仓 CLI 退出码。
3. **证据命名空间**：所有跨仓引用强制 `<repoKey>:EV-xxx`，任何裸写 `EV-xxx` 在领域校验器与 `verify` 命令中必须判为失败。
4. **防幻觉与观察边界**：结构热点/耦合仅计为观察项覆盖仓数（`affectsDifficultyRankingOrResume = false`）；`LANDED + RELEASED` 不得表述为生产上线；无 Verified Outcome 时禁止业绩/线上指标数字。
5. **覆盖率与打包门禁**：核心总覆盖率 ≥ 80%、`application + domain`（不含 `facades`）≥ 90%；`gca` CLI 独立包继续保持零 `PySide6`/`shiboken6`/QML 混入。

## 3. 分阶段实施路线

### Phase 0：契约冻结与多仓 Golden Fixture（预计 1 天）

**目标**：先立测试夹具与版本化 JSON Schema，为后续阶段建立确定性基线。

- 新增版本化 Schema：
  - `schemas/portfolio-summary/v1/portfolio-summary.schema.json`
  - `schemas/portfolio-resume/v1/portfolio-resume.schema.json`
- 新增多仓测试夹具构建器 `tests/helpers/portfolio_fixture.py`：
  - 合成 3 个跨 2 个分组的本地 Git 仓库（`platform-api`、`billing-service`、`ops-tool`）；
  - 覆盖双邮箱同一开发者、仅作者分支提交（`AUTHORED_ONLY`）、合并提交、零命中仓库、同名目录冲突与已验证成果 YAML。
- 编写首批失败契约测试 `tests/unit/test_portfolio_schemas.py`。

**验收标准**：Schema 合法且可由 `jsonschema` 验证；Golden 多仓夹具可在 2 秒内确定性生成。

### Phase 1：Pure Domain 跨仓聚合与证据校验引擎（预计 1.5 天）

**目标**：在纯领域层实现可复用的跨仓模型、汇总不变量、证据命名空间与跨项目简历候选规则。

- 新增领域模型 `src/git_contribution_analyzer/domain/models/portfolio.py`：
  - `PortfolioManifest`、`PortfolioGroup`、`PortfolioRepoSpec`、`PortfolioIdentityRule`
  - `PortfolioSnapshot`、`PortfolioSummary`、`PortfolioResumeCandidate`、`PortfolioVerificationReport`
- 新增领域服务：
  - `src/git_contribution_analyzer/domain/services/portfolio_aggregation.py`：聚合各成员仓事实、分组汇总、高置信度能力覆盖计数、观察型结构信号覆盖计数与确定性 `portfolioSnapshotId`（canonical JSON SHA-256）。
  - `src/git_contribution_analyzer/domain/services/portfolio_resume_rules.py`：跨项目经历分组筛选、`<repoKey>:EV-xxx` 绑定、声明强度上限校验与确定性无 LLM 模板生成。
  - `src/git_contribution_analyzer/domain/services/portfolio_verifier.py`：账实一致性不变量检查 + 衍生 Markdown/JSON 简历 `<repoKey>:EV-xxx` 存在性与裸写检查。
- 单元测试覆盖率 ≥ 95%（`tests/unit/test_portfolio_aggregation.py`、`test_portfolio_resume_rules.py`、`test_portfolio_verifier.py`）。

### Phase 2：Portfolio Workspace 适配器与配置持久化（预计 1 天）

**目标**：实现 `.gca-portfolio/` 目录、清单读写、相对路径解析、运行锁与持久化运行记录存储。

- 定义端口 `src/git_contribution_analyzer/application/ports/portfolio_store.py`。
- 实现适配器 `src/git_contribution_analyzer/adapters/workspace/portfolio_workspace.py`：
  - 严格 UTF-8 YAML 解析与 Pydantic 校验（含 `repoKey` 唯一性与合法字符校验）；
  - 使用 `portalocker` 提供 Portfolio 级并发保护；
  - 持久化不可变 `runs/<run-id>.json` 与报告导出，不暴露成员仓本机绝对路径。
- 集成测试 `tests/integration/test_portfolio_workspace.py`。

### Phase 3：Application 用例与跨仓批量编排（预计 2 天）

**目标**：打通端到端业务编排，复用单仓用例实现批量初始化、同步、身份统一、评估、简历合成与校验。

- 新增 Application 用例（`src/git_contribution_analyzer/application/use_cases/`）：
  - `init_portfolio.py`（含本地 `--scan-root` 仓库发现与分组模板生成）
  - `get_portfolio_status.py`（检查成员仓存在性、分支、索引状态与未确认身份告警）
  - `sync_portfolio.py`（跨仓并发同步、成员仓级故障隔离、`PARTIAL` 汇总状态与协作取消）
  - `assess_portfolio.py`（按统一身份映射复用单仓 `analyze`/`assess`，组装 `portfolio-summary/v1`）
  - `generate_portfolio_resume.py`（复用单仓证据与可选 Verified Outcomes，支持 `--no-llm` 与 `portfolio-resume-v1` LLM 任务及安全降级）
  - `verify_portfolio.py`（离线核验运行摘要与人工审阅版 Markdown 简历）
- 新增 Prompt 模板 `src/git_contribution_analyzer/prompts/portfolio_resume/v1/` 及严格允许列表校验器。
- 集成测试 `tests/integration/test_portfolio_lifecycle.py`（含部分失败、取消、双邮箱归并、LLM 降级与防幻觉拦截）。

### Phase 4：CLI `gca portfolio` 命令族与报告渲染（预计 1.5 天）

**目标**：向用户交付稳定、脚本友好的 CLI 与中英双语 Markdown/JSON 报告输出。

- 在 `src/git_contribution_analyzer/cli/` 新增 `portfolio_commands.py` 并挂载到主 Typer 应用：
  - `gca portfolio init | status | sync | assess | resume | verify`
  - 统一 `--json` 输出信封、稳定退出码与 Windows 非 UTF-8 stdout 安全输出。
- 新增渲染器 `src/git_contribution_analyzer/adapters/reporting/portfolio_markdown.py`：
  - 渲染批次 `README.md`（口径、合并结果、分组摘要、仓库明细、导航、证据限制）与跨项目简历 Markdown。
- E2E 测试 `tests/e2e/test_portfolio_cli_lifecycle.py`。

### Phase 5：可选 GUI Portfolio 视图、性能基准与发版就绪验收（预计 2 天）

**目标**：保持 CLI 与 GUI 体验一致，完成文档与三平台质量验收。

- 在 `application/facades/` 扩展 Portfolio facade，并在 `adapters/gui/` 增加 Portfolio 页面（仓库组清单、批量同步进度与协作取消、汇总表格与导出）。
- 新增 20–50 合成仓库批量基准脚本 `scripts/benchmark_portfolio.py` 并记录基准数据。
- 同步更新中英双语文档：`README.md`、`README.zh-CN.md`、`doc/cli/cli-reference.md`、`doc/zh-CN/cli-reference.md`、`doc/architecture/architecture.md`、`doc/zh-CN/architecture.md`、`CHANGELOG.md`、`doc/releases/0.6.0.md`、`doc/zh-CN/release-0.6.0.md`。
- 全量验收门禁：
  - `ruff check .`、`mypy src`
  - 全量核心 `pytest`（核心覆盖率 ≥ 80%，Application + Domain ≥ 90%）+ 无头 GUI 测试
  - `pytest tests/e2e/test_release_readiness.py`
  - `python -m build` + `scripts/verify_wheel.py` + 独立包校验（CLI 零 Qt 混入）

## 4. 建议前置依赖与启动顺序

1. 先完成当前 12 个 Dependabot PR 收口（已同步在依赖升级提交中验证 `pytest 9`、`mypy 2`、`rich 15`、`portalocker 4`、`gitpython 3.2` 与新版 Actions），确保 `main` 基线与三平台 CI 全绿；
2. 审阅确认本计划中的 `portfolio.yml` 结构与 `portfolio-summary/v1` 字段契约后，即按 Phase 0 -> Phase 5 迭代开发。
