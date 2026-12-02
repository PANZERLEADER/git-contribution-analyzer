# GCA 1.0.0 发布说明

[English](https://github.com/PANZERLEADER/git-contribution-analyzer/blob/v1.0.0/doc/releases/1.0.0.md)

GCA **1.0.0** 是 Git Contribution Analyzer 首个 **Production / Stable（生产稳定）** 正式版本 ——
面向个人与开源工程团队的本地确定性 Git 证据引擎、跨平台桌面端与纯标准库只读 MCP 2.0 服务端。

## 核心新增与改进

- **纯原生批量 Git 索引引擎与最高 91% SQLite 磁盘瘦身**：
  - 将热路径上的 PyDriller 逐提交解析替换为原生批量 `git log --no-walk=unsorted --stdin --root --raw --numstat -M -z`、批量 `git check-mailmap --stdin`、流式管道 `git patch-id --stable` 与单次内存 DAG 遍历 `first_release_tags`。
  - 从核心运行时依赖中移除 `pydriller`（连带精简 `gitpython`、`gitdb`、`smmap`、`lizard`、`pytz`、`types-pytz` 共 7 个依赖包），修复文本文件被误判为二进制的隐患，同时完整保留缺失 Gitlink（`160000`）兼容处理。
  - SQLite 索引升级为分块批量写入与 WAL 安全高性能 Pragma；保留 `structural_edge_occurrences` 历史表向后兼容迁移，默认不再展开写入未被查询的 $O(K^2)$ 路径对明细（精确保留 `structural_commit_facts.edge_count` 与 `structural_file_occurrences`），全量 `gca index` 后自动执行 `VACUUM` 与 WAL 截断回收磁盘空间。
- **MCP 2.0 只读工具从 8 个扩展至 12 个**：
  - 新增 `gca_list_outcomes`、`gca_generate_brag`、`gca_generate_wrapped` 与 `gca_generate_spotlight`，全面支持单仓与多仓 Portfolio 自动识别、可选内联 SVG 卡片输出，并严格脱敏宿主机绝对路径与个人原始邮箱。
  - 新增根目录 `glama.json` 清单，并将 `packaging/mcp/server.json` 与 `integrations/claude-plugin/` 同步至 `1.0.0`。
- **`gca-gui` 桌面端全面对齐 `1.0.0` 能力**：
  - 严守 `application`/`domain` 与 Qt 隔离红线，通过 `GuiApplicationFacade`、`GuiController` 与 `Main.qml` 新增 **Claim Audit（防幻觉草稿逐行审计）** 与 **Wrapped & Spotlight（工程画像与发版聚焦）** 专属页面，支持 `public`/`strict` 隐私模式、`1200×630` SVG 与离线交互式 HTML 导出及一键打开。
- **确定性 Homebrew Formula 与自动化版本防漂移门禁**：
  - 新增 `scripts/render_homebrew_formula.py`，从 `uv.lock` 确定性生成全部跨平台运行时依赖 `resource` 块，并在 `tests/e2e/test_release_readiness.py` 中强制守护分发清单与文档版本一致性。

## 1.x 稳定兼容承诺

自 `1.0.0` 起，GCA 正式遵循语义化版本（Semantic Versioning）`1.x` 向后兼容契约：

- **CLI 与退出码**：既有命令名、参数、版本化 JSON 输出信封与稳定退出码契约（含 Provider 失败且禁降级返回 `6`）在 `1.x` 内保持向后兼容。
- **版本化 Schema 与历史 Run 回放**：`schemas/` 下全部 30 个版本化 JSON Schema 与既有持久化 `analysis_runs` / Portfolio 运行记录回放保持兼容；后续规则演进均通过新规则/Schema 版本增量引入，绝不重写历史结果。
- **SQLite 工作区与可逆身份**：`0.2.0`–`0.9.x` 创建的工作区执行 `status`、`doctor`、`sync` 或 `index` 时自动增量迁移，完整保留已确认身份与活跃可逆合并事件（`ALIAS_MAP`）。
- **MCP 2.0 与 GitHub Action 契约**：12 个只读 MCP 工具、内置 Prompts/Resources 与根目录 `action.yml` 输入输出在 `1.x` 内稳定兼容（支持通过 `v1` 浮动标签引用）。
- **观察态结构信号隔离**：`structural-signals-v1` 与 `community-baseline-v1` 保持 observation-only，`automaticDifficultyPromotion` 固定为 `false`。

## 兼容性与升级

- 100% 向后兼容 `0.1.0`–`0.9.1` 工作区、SQLite 迁移、`outcomes.yml`、CLI 退出码、JSON Schema 与 MCP 2.0 契约。
- 既有的大型 `.gca/index.sqlite` 工作区可直接运行 `gca index <repo>` 触发自动瘦身与空间回收（完整保留已确认身份与活跃合并记录）。

## 验证情况

- `ruff`、`mypy --strict`、核心全量测试（核心总覆盖率 `88%`、`application` + `domain` 覆盖率 `92%`）、无头 Qt/QML GUI 测试、隔离环境 wheel 生命周期校验、5/5 防幻觉基准及双语文档/发布就绪门禁均已通过。
