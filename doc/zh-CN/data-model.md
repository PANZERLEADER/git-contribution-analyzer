# GCA 数据模型

[中文文档索引](README.md) | [English](../architecture/data-model.md)

## 工作区

每个被分析仓库拥有独立的 `.gca/` 工作区：

```text
.gca/
  config.yml
  meta.json
  index.sqlite
  locks/
```

除人工身份确认、持久化 run、经过验证的外部输入和 LLM 审计/缓存外，数据库内容都可以从 Git
重新构建。执行数据库降级前，应备份 `index.sqlite`。

## Git 索引表

| 表 | 用途 |
|---|---|
| `repositories` | 仓库根目录、Git 目录和默认分支 |
| `refs` | 观测到的 branch/tag 及其活跃状态 |
| `commits` | 作者、时间、消息、patch/revert 元数据和 diff 汇总 |
| `commit_parents` | 有序父提交关系，包括 merge |
| `file_changes` | 每次提交的路径、变更类型、二进制标记和有效行数 |
| `commit_delivery` | `AUTHORED_ONLY`、`LANDED`、`RELEASED`、`REVERTED` 证据 |
| `persons` | 仓库范围内的规范 Person 身份 |
| `identity_aliases` | 精确邮箱、mailmap 和人工别名证据 |
| `identity_merge_events` | 可逆 Person 合并快照和 alias 移动记录 |

身份别名不会通过模糊名称自动合并。生成简历前，Person 必须经过显式确认。可逆合并会保留
inactive source Person 并记录其 target redirect，历史 run JSON 保持不变。

## 分析表

| 表 | 用途 |
|---|---|
| `analysis_runs` | 带版本的 `ANALYSIS`、`WORK_ASSESSMENT`、`WORK_ASSESSMENT_SERIES` 或 `RESUME` run 和结果 JSON |
| `contribution_items` | 分析 run 中稳定分组的工作事项 |
| `evidence` | claim 引用的 commit/path/metric 证据 |
| `capability_assessments` | 有 Evidence 支持的技术能力信号 |
| `llm_invocations` | 不含 API key 的 Provider/model/prompt/schema/status 审计 |
| `llm_cache` | 以 request hash 为键的已验证结构化 Provider 响应 |

工作评估和简历结果存储在 `analysis_runs.result_json`。即使后续规则版本变化，历史结果仍可以重放。

## 结构基线表

| 表 | 用途 |
|---|---|
| `structural_commit_facts` | 有效索引提交元数据和事实规则版本 |
| `structural_file_occurrences` | 按 commit 保存所有非零有效文件 occurrence |
| `structural_edge_occurrences` | 保留用于向后兼容迁移的可选文件对明细表；默认不再展开写入以大幅压缩 SQLite 体积，共变边按需由 `structural_file_occurrences` 确定性聚合 |
| `structural_baselines` | 不可变的仓库/分支/范围/cutoff baseline 身份和状态 |
| `structural_file_counts` | 一个 baseline 的 lifetime/recent 文件计数 |
| `structural_edge_counts` | 一个 baseline 的 lifetime/recent 文件对计数 |
| `structural_materializations` | 带版本 hotspot/coupling JSON 和内容 hash |

Occurrence 是可从本地 Git 重建的观察数据，低于展示阈值时也会保留。只有 `COMPLETED` baseline
可消费；不完整状态只用于诊断。prune 只删除可重建 baseline 聚合，不删除 Git 事实或历史分析 run。

## 数据库迁移

- `0001_initial`：仓库和初始 run 状态。
- `0002_git_index`：ref、commit、file change、delivery 和 identity。
- `0003_analysis`：Contribution Item、Evidence 和能力结果。
- `0004_llm_audit`：调用审计和响应缓存。
- `0005_run_types`：显式 run type 和可选父 run。
- `0006_identity_merges`：可逆 Person 合并事件和 redirect。
- `0007_structural_baselines`：结构事实、occurrence、baseline 和 materialization。

打开工作区时会自动执行升级。降级属于维护操作，必须先备份数据库。集成测试覆盖
迁移与仓库生命周期路径。

## Brag Document 契约与成果簿账本（`0.8.0`）

- **Brag Document 契约（`schemas/brag/v1.json`）**：版本化 JSON Schema 契约，覆盖单仓
  （`BRAG_DOCUMENT`）与多仓（`PORTFOLIO_BRAG_DOCUMENT`）年度/季度个人成果簿（`ruleVersion: "brag-rules-v1"`），
  严守防幻觉与隐私边界，不含原始邮箱与团队排名。
- **成果簿账本（`.gca/outcomes.yml` 与 `.gca-portfolio/outcomes.yml`）**：向后兼容扩展既有
  verified outcomes YAML 结构，新增可选字段 `evidenceIds`（绑定 `EV-xxx` 或 `<repoKey>:EV-xxx`）与
  `tags`；通过 `gca outcome add|list|remove` 在工作区文件锁保护下原子写入，并由 `gca brag`、
  `gca wrapped` 与 `gca resume` 自动发现加载。
- **反水分工程画像（`schemas/wrapped/v1.json`）**：覆盖单仓（`WRAPPED`）与多仓
  （`PORTFOLIO_WRAPPED`）年度/季度公开分享卡片的版本化 JSON 契约（`ruleVersion: "wrapped-rules-v1"`）。
  在纯领域层强制执行 `public` / `strict` 隐私脱敏模式，显式剥离 `AUTHORED_ONLY` 与
  `REVERTED` 水分提交，并支持零外链 `1200×630` SVG 卡片、离线交互式 HTML 与 Markdown 导出。
- **开源发版工程聚焦（`schemas/spotlight/v1.json`）**：面向开源发版的版本化 JSON 契约
  （`RELEASE_SPOTLIGHT`，`ruleVersion: "spotlight-rules-v1"`）。支持显式或自动解析
  Release Tag 区间，聚合带 `EV-xxx` 溯源的核心交付亮点与模块演进，并按字母序输出贡献者致谢，
  绝不包含个人排名、评分或原始邮箱。
- **简历与周报防幻觉审计（`schemas/audit/v1.json`）**：逐条审计简历、Brag Document 或周报
  草稿的版本化 JSON 契约（`CLAIM_AUDIT`，`ruleVersion: "claim-audit-rules-v1"`）。自动兼容
  单仓与多仓 Portfolio，拦截未合入/已回滚提交引用、无佐证量化指标、越级 `LED` 声明及伪造/裸
  `EV-xxx` 引用。
