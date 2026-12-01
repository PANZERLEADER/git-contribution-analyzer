# Git Contribution Analyzer (GCA) 多平台 Agent 开发规范

本文件是 `git-contribution-analyzer` 仓库的**跨平台唯一事实源（Single Source of Truth）**，适用于 Antigravity、OpenAI Codex / ChatGPT、Claude Code、Cursor、GitHub Copilot 及 Gemini CLI 等 AI 编程平台。

## 1. 项目定位与代码地图

GCA 是本地化、基于确定性 Git 证据的贡献分析工具，提供 `gca` CLI 与可选的 PySide6/QML 桌面端 `gca-gui`。

```text
src/git_contribution_analyzer/
├── domain/        # 纯领域模型与确定性规则（贡献、工作量、难度、排名、简历声明上限、结构信号）
├── application/   # 用例、EvidenceSnapshot、Provider 任务编排、facade 与端口定义（ports）
├── adapters/      # Git/PyDriller、SQLite（含 Alembic 迁移）、LLM Providers、YAML outcomes、报告渲染、GUI
├── cli/           # Typer 命令、版本化 JSON 输出信封与稳定退出码映射
└── prompts/       # 版本化 LLM Prompt 模板（assessment/v1, resume/v1 等）
schemas/           # 版本化 JSON Schema 契约（禁止静默破坏兼容）
tests/             # unit / integration / e2e（含 Golden 仓库与发布就绪门禁）
scripts/           # 构建验证（verify_wheel/verify_standalone/verify_gui_standalone）、基准与代码智能脚本
doc/               # 架构、CLI、指南、提案、计划、发布说明及 doc/zh-CN/ 简体中文镜像
```

## 2. 架构与产品红线（不可违反）

### 2.1 四层单向依赖与 GUI 隔离
- 依赖方向固定为：`CLI / adapters/gui -> application -> domain -> application/ports -> adapters`。
- `domain` 严禁导入 CLI、SQLite、HTTP、Command Provider 或 Qt 模块。
- `application` 与 `domain` 严禁导入 `PySide6` / `shiboken6`；`adapters/gui` 只能调用 application facade，严禁解析 CLI 文本输出或直查 SQLite。
- GUI 取消必须协作式进行（在事务安全点检查），严禁强杀 Qt 工作线程；同仓写入受 `workspace_lock` 保护。
- `gca` CLI 独立构建产物严禁混入 `PySide6`、`shiboken6` 或 QML 资源（由 `gca.spec` 与 `scripts/verify_standalone.py` 强制门禁守护）。

### 2.2 确定性事实优先与防幻觉边界
- Git 事实、交付状态（`AUTHORED_ONLY`、`LANDED`、`RELEASED`、`REVERTED`）、工作量分档、工程难度、Evidence ID 与声明强度上限完全由确定性规则计算。
- LLM Provider 仅可润色摘要与解释，**绝不能**篡改事实、更改完成状态/工作量/难度、注入排名数据或突破 `CONTRIBUTED` / `IMPLEMENTED` / `LED` 上限（纯 Git 证据绝不解锁 `LED`）。
- 历史结构基线与热点/耦合信号（`structural-signals-v1`、`community-baseline-v1`）保持 **observation-only**，`automaticDifficultyPromotion` 固定为 `false`，不得影响工作量、难度、排名、简历结论或 LLM 上下文。

### 2.3 兼容性、可逆身份与数据安全
- SQLite 迁移必须保持增量向后兼容，旧版本工作区（`0.2.0`–`0.5.x`）打开 `status`/`doctor`/`sync`/`index` 时自动迁移，不得要求重跑 `gca init`。
- 全量 `index` 与增量 `sync` 必须保留已确认身份及活跃可逆身份合并事件（`ALIAS_MAP`）。
- 保持 CLI 退出码契约（如 Provider 失败且禁降级时返回 `6`）、版本化 JSON Schema 与既有持久化运行记录回放兼容；新增规则信号须通过新规则版本演进，禁止重写历史运行结果。

### 2.4 安全与隐私红线
- API 密钥仅通过环境变量解析，严禁写入 `.gca/config.yml`、日志或新增明文密钥 CLI 参数。
- Command Providers（`codex-cli`、`claude-cli`）必须在隔离临时目录运行并禁用工具与 MCP，不得向外部模型暴露仓库源码或原始邮箱。
- **严禁提交**个人真实姓名、非示例域名邮箱（仅允许 `@example.com` / `@example.org` / `@example.net` / `@users.noreply.github.com`）、本机绝对路径（含正/反斜杠盘符工作区路径与 `/Users/`、`/home/`）、凭据、私有报告、`.gca/`、`.codegraph/` 或 `.understand-anything/`。

## 3. 代码风格与双语文档规范

- Python `>=3.12`，行宽 `100`，遵循 `pyproject.toml` 中的 `ruff`（`E,F,I,UP,B,SIM,RUF`）与 `mypy --strict`。
- 面向用户的 CLI、配置、行为或发布变更，须同步更新英文文档与简体中文文档（`README.md` / `README.zh-CN.md`、`doc/` / `doc/zh-CN/`）。
- 提交信息使用清晰、聚焦单一主题的 Conventional Commits（如 `feat:`、`fix:`、`docs:`、`test:`、`chore:`）。

## 4. 变更前必跑质量门禁

在提交代码或声称任务完成前，按改动范围运行以下本地验证（Windows 示例使用 `.venv`）：

```powershell
# 代码检查与严格类型检查
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe -m mypy src

# 核心测试与发布就绪门禁（含隐私、防漂移与包边界断言）
.\.venv\Scripts\python.exe -m pytest tests/e2e/test_release_readiness.py
.\.venv\Scripts\python.exe -m pytest --ignore-glob="*gui*" --cov=git_contribution_analyzer --cov-report=term-missing

# 若改动涉及 GUI，需无头运行 GUI 测试
$env:QT_QPA_PLATFORM = "offscreen"
$env:QT_QUICK_BACKEND = "software"
.\.venv\Scripts\python.exe -m pytest -k gui

# 若改动涉及打包或依赖，校验 wheel 构建与隔离生命周期
.\.venv\Scripts\python.exe -m build
.\.venv\Scripts\python.exe scripts/verify_wheel.py
```

覆盖率硬门禁（与 `.github/workflows/ci.yml` 一致）：核心总覆盖率 ≥ `80%`，`application` + `domain`（不含 `facades`）覆盖率 ≥ `90%`。

## 5. 本地代码智能与规则单源维护

- 重大源码变更后可运行 `.\scripts\code-intelligence.ps1 codegraph-sync` 同步本地符号图谱（详见 `doc/guides/code-intelligence.md`）。
- **规则单源防漂移**：新增或调整项目级规则时，**仅编辑本文件 `AGENTS.md`**；不要将正文复制到 `CLAUDE.md`、`GEMINI.md`、`.cursor/rules/project-rules.mdc` 或 `.github/copilot-instructions.md`（由 `test_release_readiness.py` 自动断言守护）。

## 6. 按需技能（Progressive Disclosure）

执行专项多步骤任务时，按需阅读 `.agents/skills/` 中对应 `SKILL.md`：

- SQLite 迁移与版本化 JSON Schema 演进：[schema-and-migration-change](.agents/skills/schema-and-migration-change/SKILL.md)
- 发版前质量、打包与隐私就绪检查：[release-readiness-check](.agents/skills/release-readiness-check/SKILL.md)
