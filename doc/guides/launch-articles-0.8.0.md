# GCA 0.8.0 Community Launch Articles & Show HN Drafts

Ready-to-publish bilingual drafts for Hacker News (Show HN), Reddit (`r/programming`, `r/ClaudeAI`),
V2EX, Juejin, and X.

---

## Draft 1 (English · Show HN / Reddit)

### Title
**Show HN: GCA – Local-first Git evidence engine & read-only MCP server to stop LLMs from hallucinating your resume and weekly updates**

### Body
Whenever I asked an LLM to read `git log` and draft a weekly recap, Brag Document, or resume
bullets, it consistently fell into four subtle hallucination traps:

1. **Conflating unmerged branches with shipped work** (treating `AUTHORED_ONLY` commits as landed features).
2. **Inventing impact numbers** ("improved latency by 40%") out of thin air from a commit message.
3. **Overclaiming leadership** (turning routine bug fixes into "Led system architecture").
4. **Citing broken or ambiguous evidence** across multi-repository setups and multiple Git emails.

So I built **Git Contribution Analyzer (GCA)** — a local-first Python 3.12+ tool that separates
deterministic Git facts from optional LLM phrasing:

- **10-second zero-friction tryout** in any local Git repo:
  ```bash
  uvx --from git-contribution-analyzer gca recap --open
  ```
  It reads your local `git config user.email`, incrementally indexes `.gca/` (excluded locally via
  `.git/info/exclude`), separates `LANDED+RELEASED` from `AUTHORED_ONLY`, and opens a zero-CDN,
  single-file interactive HTML report with dark/light toggle, SVG charts, and clickable `EV-xxx`
  evidence drawers.
- **Pure-stdlib read-only MCP 2.0 server** (`gca serve --mcp --workspace .`): zero extra runtime
  dependencies, exposing 7 tools, 4 built-in prompts (`standup-recap`, `weekly-report`, `brag-doc`,
  `audit-resume-claims`), and 2 resources so Antigravity, Claude Code, Codex, and Cursor can query
  evidence and run offline `gca_verify_citations` without ever seeing raw source diffs or emails.
- **Brag Document ledger (`gca outcome add` + `gca brag --year 2026 --open`)**: link signed,
  verified business metrics (`outcomes.yml`) to real `EV-xxx` IDs throughout the year.

Live interactive HTML demo (offline single-file, zero CDN):
`https://panzerleader.github.io/git-contribution-analyzer/`

GitHub:
`https://github.com/PANZERLEADER/git-contribution-analyzer`

Crucially, GCA is **developer-owned, not a manager surveillance dashboard** — raw commit/LOC counts
never score people, and pure Git evidence never unlocks `LED` claims. Would love feedback on the
deterministic evidence model and MCP workflow!

---

## Draft 2 (简体中文 · V2EX / 掘金 / 知乎)

### 标题
**为什么我不再直接把 `git log` 丢给大模型写周报和简历：用纯 Python 标准库手写了一个本地防幻觉证据引擎 + 只读 MCP Server**

### 正文提纲
1. **痛点切入**：每次写周报、季度复盘、晋升自评（Brag Document）或更新简历时，把 `git log` 直接喂给大模型，几乎一定会遇到 4 类隐蔽幻觉：
   - 把还没合入主干的分支提交当成“已上线功能”；
   - 根据一句 `perf: add index` 凭空编造“查询性能提升 45%”；
   - 把普通修复改写成“主导了核心架构重构”；
   - 多仓库、多邮箱（公司邮箱 + 个人邮箱）漏算或重复计数。
2. **核心架构设计（克制与确定性）**：
   - **事实与表达彻底分离**：SQLite 本地索引 + 确定性规则计算 `LANDED / RELEASED / AUTHORED_ONLY / REVERTED`、Patch-ID 去重、工程难度与声明强度上限（纯 Git 证据绝不解锁 `LED`）。
   - **零新增第三方依赖的纯标准库实现**：只读 MCP 2.0 Server（7 个 Tools + 4 个 Prompts + 2 个 Resources，带白名单路径沙箱，不输出源码 diff 与原始邮箱）与单文件零 CDN 交互式 HTML 报告均基于 Python 标准库实现，大厂内网离线直接可用。
   - **日常成果簿闭环**：`gca outcome add` 随手把压测/线上真实收益绑定到 `EV-xxx` 证据，年底 `gca brag --year 2026 --open` 一键导出带完整证据链的述职/晋升交互式 HTML。
3. **10 秒本地零配置体验**：
   ```bash
   uvx --from git-contribution-analyzer gca recap --open
   ```
   无需预先配置，自动读取本地 `git config user.email`、自动增量索引 `.gca/`（本地写入 `.git/info/exclude`，不污染仓库）并直接在浏览器打开近 7 天交互式 HTML 报告。
4. **在线交互式 Demo 与开源地址**：
   - 在线 Demo 展厅：`https://panzerleader.github.io/git-contribution-analyzer/`
   - GitHub 仓库：`https://github.com/PANZERLEADER/git-contribution-analyzer`
   - 明确立意：**归开发者自己所有的工程记忆工具，绝不做管理层代码量监工大盘。**
