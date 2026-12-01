# 提案：GCA 0.6.0 多仓库组合（Portfolio）跨项目贡献分析

## 1. 决策摘要

本提案建议采用**方案二：声明式 Portfolio 清单 + 联邦聚合引擎 + 独立 `.gca-portfolio/` 工作区**，在 GCA 现有四层架构（Domain / Application / Adapters / CLI & GUI）之上扩展原生跨仓库分析与跨项目简历合成能力。

推荐方案满足以下核心约束：

- **复用单仓自治基座**：每个子仓库继续由现有 `.gca/index.sqlite`、`EvidenceSnapshot` 和单仓 `workspace_lock` 独立索引与维护，不引入巨型跨仓单库复制所有提交；
- **统一跨仓身份归一**：在 Portfolio 层声明规范 Person 与精确邮箱/别名映射规则，统一作用于所有成员仓库，继续遵守“禁止静默模糊合并、显式可逆审计”的原则；
- **强制跨仓证据命名空间**：所有跨仓输出统一采用 `<repoKey>:EV-xxx`（如 `billing-service:EV-010`），彻底杜绝单仓局部 `EV-001` 跨仓冲突；
- **账实可校验**：原生输出版本化 `portfolio-summary/v1` 与 `portfolio-resume/v1` JSON Schema，并提供 `gca portfolio verify` 对单仓合计、分组汇总和 `<repoKey>:EV-xxx` 回溯执行确定性核验；
- **严格继承确定性与防幻觉红线**：`LANDED + RELEASED` 仍只代表目标分支可达而不等同于生产上线；结构热点/耦合信号仅汇总为观察计数，不进入难度、排名或简历强度；纯 Git 证据绝不解锁 `LED`，无 Verified Outcome 时禁止生成业务成效数字；
- **零外部平台依赖**：纯本地 Git + SQLite，不依赖 GitHub/GitLab API、Forge 权限或网络拉取；
- **零单仓回归**：现有 `gca init/index/sync/analyze/assess/resume/structural` 命令、退出码与既有 Schema 保持 100% 向后兼容。

## 2. 问题与目标

### 2.1 当前问题

截至 `0.5.1`，GCA 在单仓库维度已具备完整的索引、身份归一、工作量/难度评估、周期趋势、历史结构基线与简历候选生成能力。但在真实多微服务/多仓库场景（例如一次分析 10–30 个关联仓库）中，用户面临 5 个明显断点：

1. **手工编排成本高**：需要对每个仓库逐一执行 `init -> index -> identities map -> analyze -> assess -> resume -> report`，缺乏批量发现、增量同步与失败续跑机制；
2. **跨仓身份映射重复且易漏**：同一开发者在公司/个人多邮箱间切换时，必须在每个子仓重复配置 `identities map`，难以保证全组合口径一致；
3. **跨仓汇总依赖人工拼装**：目前没有标准的跨仓合并摘要契约，用户需手写脚本或手工统计总提交、已交付、工作簇与难度分布，极易出现账实偏差；
4. **Evidence ID 跨仓冲突**：不同仓库各自从 `EV-001` 编号，合并编写跨项目简历时若未加仓库前缀会导致证据指向歧义，且缺乏自动回溯校验；
5. **跨项目简历无法原生合成**：`gca resume` 仅覆盖单仓库，无法按业务项目组（Group）聚合成面向求职或技术复盘的跨项目结构化简历。

### 2.2 功能目标

1. 支持通过声明式清单（`portfolio.yml`）管理多仓库组合，支持显式仓库列表、本地扫描根目录（`roots`）及排除规则（`exclude`），并支持按业务域分组（`group`）；
2. 支持 Portfolio 级统一身份归一配置（精确邮箱、显式别名与大小写敏感审计），一次定义即可复用到全部成员仓库；
3. 提供 `gca portfolio init/status/sync/assess/resume/verify` 命令族，全部支持 `--json` 版本化输出与 `--no-llm` 离线确定性执行；
4. 发布 `schemas/portfolio-summary/v1` 与 `schemas/portfolio-resume/v1` 正式 JSON Schema，内置单仓明细、分组摘要、总计、高置信度能力覆盖仓数、观察型结构信号覆盖仓数与证据限制声明；
5. 强制所有跨仓引用使用 `<repoKey>:EV-xxx` 格式，并在 `gca portfolio verify` 中提供一键账实核对与引用存在性校验；
6. 在 `gca-gui` 提供复用 Application Facade 的 Portfolio 列表、批量同步进度/协作取消、跨仓汇总与导出视图。

### 2.3 非功能目标

- **确定性**：相同成员仓 Git 基线、筛选条件、身份映射与规则版本生成相同的 `portfolioSnapshotId` 与 canonical JSON；
- **故障隔离与可恢复**：单个成员仓索引或分析失败不中断其余仓库，结果显式标记 `PARTIAL` 并记录失败原因与可重试清单；
- **可取消与并发安全**：跨仓任务遵守现有 progress/cancellation port，按子仓 `workspace_lock` 隔离写入；
- **隐私边界**：默认不把成员仓本机绝对路径写入对外简历或 LLM 上下文，Prompt 仅接收脱敏后的允许列表摘要；
- **跨平台与打包边界**：Windows/Linux/macOS 行为一致，CLI 独立构建包继续保持零 PySide6/Qt 依赖。

### 2.4 明确非目标（Non-Goals）

- 不接入 GitHub / GitLab / Gitea 等 Forge API，不自动 `git clone` 远端仓库；
- 不计算跨仓库文件共同变更矩阵（跨仓提交时间戳不具原子性，噪声远大于信号）；
- 不基于跨仓提交数或代码行数生成单一绩效总分或跨团队员工排名；
- 不在本版本启用 `difficulty-rules-v2` 自动难度提级（仍独立受双人校准门槛控制）；
- 不修改既有单仓 `analysis`、`work-assessment`、`resume`、`status` 的既有版本 Schema。

## 3. 候选方案对比

| 维度 | 方案一：单一巨型跨仓 SQLite | 方案二（推荐）：声明式清单 + 联邦聚合 + `.gca-portfolio/` | 方案三：纯外部后处理脚本拼接 JSON |
|---|---|---|---|
| 单仓复用度 | 低，需重写单仓索引与迁移逻辑 | **高**，完全复用现有单仓 `.gca/`、规则与锁 | 中，依赖外部先手工跑完单仓 CLI |
| 增量同步与断点续跑 | 锁粒度粗，单仓出错易污染全局事务 | **优秀**，单仓事务独立，支持部分成功与重试 | 差，缺乏统一状态与同步编排 |
| 身份归一一致性 | 强 | **强**（清单统一声明，同步下发校验） | 弱，需人工保证各仓配置一致 |
| GUI / CLI 复用 | 改造成本极高 | **自然融入 Application 层**，CLI 与 GUI 共享用例 | 无法接入 `gca-gui` 与统一 Schema |
| 维护复杂度与风险 | 高（双套存储模型） | **中（清晰边界、零单仓破坏）** | 低，但产品体验割裂 |

**结论**：选择**方案二**。它在不破坏 GCA 现有单仓自治设计的前提下，以最小架构侵入完成完整产品闭环。

## 4. 关键领域与契约设计

### 4.1 Portfolio 工作区结构

在用户指定的组合目录（例如 `/path/to/my-portfolio`）下维护 `.gca-portfolio/` 与声明式清单：

```text
<portfolio-dir>/
├── portfolio.yml                     # 声明式组合配置（分组、仓库路径/扫描根、目标分支、身份规则）
└── .gca-portfolio/
    ├── meta.json                     # 工具版本、Portfolio schema 版本与指纹
    ├── runs/                         # 持久化的 PortfolioRun（assess / resume）不可变 JSON
    ├── reports/                      # 渲染后的 Markdown / JSON 汇总与跨项目简历
    └── locks/                        # Portfolio 级运行锁
```

### 4.2 `portfolio.yml` 配置草案

```yaml
schemaVersion: "1.0"
name: "backend-portfolio"
discovery:
  roots: []                           # 可选：自动发现 Git 仓库的本地目录列表
  excludePatterns:
    - "**/vendor/**"
    - "**/.venv/**"
groups:
  - name: "core-platform"
    repositories:
      - key: "platform-api"           # 组合内唯一 repoKey（用于 <repoKey>:EV-xxx）
        path: "../repos/platform-api" # 相对路径优先，避免对外泄露绝对路径
        targetBranch: "main"          # 可选，省略则沿用单仓配置或默认分支
  - name: "commerce"
    repositories:
      - key: "billing-service"
        path: "../repos/billing-service"
        targetBranch: "release/v1"
identities:
  canonicalPersons:
    - canonicalName: "alice"
      canonicalEmail: "alice@example.com"
      aliases:
        - email: "alice-personal@example.org"
        - name: "Alice Dev"
          email: "alice@example.com"
```

规则约束：
- `repoKey` 必须匹配 `^[A-Za-z0-9_.-]+$` 且在组合内全局唯一；自动发现出现同名目录时要求显式指定或自动生成 `<group>--<dirname>` 并在 `status` 提示；
- 身份归一只允许显式邮箱/精确 `(name, email)` 对映射，绝不因姓名相似自动合并；
- 输出到公开报告与 LLM 上下文时只序列化 `repoKey` 与 `group`，不泄露成员仓本机绝对路径。

### 4.3 跨仓 Evidence 命名空间与账实不变量

1. **命名空间格式**：所有跨仓报告与简历引用统一使用 `<repoKey>:EV-xxx`（连写允许 `<repoKey>:EV-001/EV-002`）。
2. **强制账实不变量**（Domain 层构造后自检，`gca portfolio verify` 可重复校验）：
   - `totals.commits == sum(r.commits for r in repositories)`
   - `totals.deliveredCommits == sum(r.delivered for r in repositories)`
   - `totals.authoredOnlyCommits == sum(r.authoredOnly for r in repositories)`
   - `groups[g].commits == sum(r.commits for r in repositories if r.group == g)`
   - `totals.completedItems / pendingItems / reworkItems / integrationItems` 及 `totals.difficulty.*` 与成员仓合计严格相等；
   - 跨项目简历中出现的每一个 `<repoKey>:EV-xxx` 必须能在对应成员仓的持久化 `assessment` / `resume` 快照中查到真实证据，且不得出现裸写 `EV-xxx`。

### 4.4 CLI 命令族设计

| 命令 | 作用 | 关键选项 |
|---|---|---|
| `gca portfolio init <dir>` | 初始化 `.gca-portfolio/` 与 `portfolio.yml` | `--scan-root`、`--group`、`--json` |
| `gca portfolio status <dir>` | 检查成员仓可用性、索引新鲜度、身份冲突与最近 run | `--json` |
| `gca portfolio sync <dir>` | 批量执行成员仓 `init`/`sync` 与身份规则对齐 | `--concurrency`、`--continue-on-error`、`--json` |
| `gca portfolio assess <dir>` | 运行跨仓确定性汇总评估，输出 `portfolio-summary/v1` | `--person` / `--all`、`--since`、`--until`、`--no-llm`、`--json` |
| `gca portfolio resume <dir>` | 合成按项目组组织的跨项目简历，输出 `portfolio-resume/v1` | `--person`、`--target-role`、`--language`、`--style`、`--max-bullets-per-group`、`--outcomes`、`--no-llm`、`--json` |
| `gca portfolio verify <dir>` | 离线验证持久化汇总账实一致与衍生简历 `<repoKey>:EV-xxx` 回溯 | `--run`、`--resume-file`、`--json` |

### 4.5 跨项目简历合成边界（`portfolio-resume-v1`）

- 默认 `--no-llm` 确定性模板按 `group` 分组聚合成员仓高价值已完成工作簇（优先 `LANDED + RELEASED`，`AUTHORED_ONLY` 单独标注不混写）；
- 启用 LLM 时新增独立任务 `portfolio-resume-v1`，输入仅包含各成员仓经脱敏的允许列表证据（带 `<repoKey>:EV-xxx` 键）、技术/业务摘要与可选 Verified Outcomes；
- 校验器严格拦截：未知 `<repoKey>:EV-xxx`、裸写 `EV-xxx`、越权 `LED` 声明、未绑定 Verified Outcome 的百分比/营收/线上指标，以及将 `LANDED/RELEASED` 改写为“生产已上线”的越界措辞。

## 5. 风险与缓解措施

| 风险 | 影响 | 缓解策略 |
|---|---|---|
| 某子仓尚未 `gca init` 或索引过期 | 汇总数据失真 | `assess`/`resume` 默认先校验子仓索引状态，缺失时报错或通过 `--refresh` 自动同步，并在摘要记录每个子仓的 `indexedHeadCommit` |
| 多仓身份别名冲突或大小写差异 | 重复计数或漏计 | 复用严格大小写敏感归一记录，摘要中显式输出 `commitsByEmail` 与 `identityAuditNotes` |
| 跨仓报告意外包含本机路径或邮箱 | 隐私泄露 | 序列化边界仅输出 `repoKey`，简历默认省略邮箱；`test_release_readiness.py` 与单元测试强制断言无本机路径泄露 |
| 20+ 仓库同步耗时过长 | CLI/GUI 体验差 | 利用 `ThreadPoolExecutor`/Qt 线程池按不同仓库并发同步，保留单仓 `workspace_lock` 与协作式取消 |
