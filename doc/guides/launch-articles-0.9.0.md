# GCA 0.9.0 Community Launch Pack (Show HN, Reddit, V2EX, Juejin, Weekly Newsletters)

Copy-ready, evidence-backed articles and directory submissions anchored on reproducible data from
`scripts/benchmark_anti_hallucination.py`, shareable `gca wrapped` cards, and the turnkey
`gca spotlight` GitHub Action.

---

## 1. English · Show HN / Reddit (`r/programming`, `r/ClaudeAI`, `r/LocalLLaMA`)

### Title
**Show HN: GCA 0.9 – Verifiable Git memory engine, anti-vanity Wrapped cards, and pure-stdlib read-only MCP to stop LLM resume hallucinations**

### Body
When you ask an LLM to read raw `git log` and draft a weekly update, Brag Document, or resume
bullets, it reliably falls into 5 subtle hallucination traps:

1. **Unmerged branch inflation**: treating `AUTHORED_ONLY` commits on unmerged feature branches as
   shipped production features.
2. **Reverted work counted as impact**: praising commits that were later reverted in production.
3. **Invented metrics**: fabricating "improved P95 latency by 45%" from a `perf: add index`
   subject line.
4. **Leadership inflation**: turning routine fixes into "Led end-to-end platform architecture".
5. **Broken/ambiguous citations**: inventing fake IDs or colliding across multi-repo setups.

We built **Git Contribution Analyzer (GCA)** — a **developer-owned, local-first** Python 3.12+
engine (Apache-2.0) that separates deterministic Git facts from optional LLM phrasing. You can
reproduce all 5 guardrail checks offline in 2 seconds via
`python scripts/benchmark_anti_hallucination.py` (5/5 traps deterministically blocked):

| ID | Hallucination Trap | GCA 0.9.0 Guardrail | Result |
|---|---|---|---|
| `H-01` | Unmerged branch inflation | Isolated as `AUTHORED_ONLY`; excluded from shipped totals | **PASS (Blocked)** |
| `H-02` | Reverted commit counted as impact | Detected revert pair (`REVERTED`/`REWORK`); stripped | **PASS (Blocked)** |
| `H-03` | Invented performance percentages | Rejected without signed `OUT-xxx` in `outcomes.yml` | **PASS (Blocked)** |
| `H-04` | Leadership overclaiming (`LED`) | Pure Git evidence never unlocks `LED` ceiling | **PASS (Blocked)** |
| `H-05` | Fake/unqualified EV citations | `gca audit` & MCP `gca_audit_claims` catch every violation | **PASS (Blocked)** |

What is new in **0.9.0**:

- **Anti-vanity Engineering Wrapped (`gca wrapped`)**: generates zero-CDN `1200×630` SVG cards
  (`--theme dark|light`) and interactive HTML showing monthly delivery rhythm and difficulty
  profile while explicitly excluding unmerged & reverted commits. Includes `--privacy strict`
  mode (anonymizes repo names and hides titles/EV IDs/outcome text) so engineers on private repos
  can still share safely.
- **Turnkey Open-Source Release Spotlight (`gca spotlight` + root `action.yml`)**: a 5-line
  GitHub Composite Action that auto-detects the latest two release tags, summarizes delivered
  milestones with clickable `EV-xxx` evidence, and lists contributors **alphabetically with zero
  rankings or LOC leaderboards**.
- **Pure-stdlib read-only MCP 2.0 server (`gca serve --mcp`)**: zero extra runtime dependencies,
  7 workspace-sandboxed tools, 4 built-in prompts (`standup-recap`, `weekly-report`, `brag-doc`,
  `audit-resume-claims`), 2 resources, and zero source diffs or emails exposed.

Try it in any local Git repo in 10 seconds with zero setup:

```bash
uvx --from git-contribution-analyzer gca recap --open
uvx --from git-contribution-analyzer gca wrapped --year 2026 --privacy strict --format svg --output wrapped.svg
```

- Live offline HTML & SVG Demo Gallery: `https://panzerleader.github.io/git-contribution-analyzer/`
- GitHub: `https://github.com/PANZERLEADER/git-contribution-analyzer`

Explicit non-goal: GCA is **not** a manager surveillance tool — raw commit/LOC counts never score
people, and pure Git evidence never unlocks `LED` claims. Curious how others verify AI-assisted
Brag Documents and release notes!

---

## 2. 简体中文 · V2EX / 掘金 / 知乎长文草稿

### 标题
**实测把 `git log` 直接喂给大模型写周报和简历的 5 类隐蔽幻觉：我用纯 Python 标准库做了防幻觉只读 MCP + 反水分年度工程画像**

### 正文结构

1. **实证开篇（不空谈概念，直接上复现脚本）**
   - 很多人习惯年底把 `git log` 复制给 Claude / ChatGPT 写年终总结、Brag Document 或简历。我们写了一个 2 秒本地可复现的基准脚本 `scripts/benchmark_anti_hallucination.py`，构造了 5 个真实开发场景（未合入特性分支、合入后被 revert 的提交、无压测数据的 `perf:` 优化、普通 bugfix、跨仓伪造证据编号）。
   - 结果非常典型：直接读 `git log` 的大模型经常把未合并分支和已回滚代码当成上线成果、凭空编造“P95 延迟降低 45%”、把修 bug 包装成“主导核心架构”。
2. **GCA 0.9.0 的核心解法：确定性事实与 LLM 表达彻底隔离**
   - **纯规则防线**：SQLite 本地索引区分 `LANDED` / `RELEASED` / `AUTHORED_ONLY` / `REVERTED`，Patch-ID 自动去重；纯 Git 证据绝不解锁 `LED` 声明；任何百分比/性能指标必须绑定签名后的 `outcomes.yml` 账本，否则离线审计直接拦截。
   - **纯 Python 标准库只读 MCP 2.0（零新增第三方依赖）**：7 个带路径白名单沙箱的只读工具 + 4 个内置 Prompts + 2 个脱敏 Resources，不输出源码 diff 与原始邮箱，大厂内网离线直接可用。
3. **0.9.0 新增两大公开分享载体**
   - **反水分工程画像（`gca wrapped`）**：一键导出 `1200×630` 零外链 SVG 卡片与交互式 HTML，清晰列出真实月度交付节奏与高难度攻关，并显式标出剔除了多少未合入/回滚水分。独创 `--privacy strict` 强匿名模式——自动隐藏仓库名、提交标题和成果正文，闭源公司工程师也能放心发朋友圈、博客和 GitHub Profile README。
   - **开源发版工程聚焦（`gca spotlight` + 官方 `action.yml`）**：开源维护者只需 5 行 YAML 即可在发版时自动生成带 `EV-xxx` 溯源的里程碑摘要、SVG 发版卡和离线 HTML，贡献者致谢严格按字母排序，绝不排座次。
4. **10 秒零配置体验与在线展厅**
   ```bash
   uvx --from git-contribution-analyzer gca recap --open
   uvx --from git-contribution-analyzer gca wrapped --year 2026 --privacy strict --format svg --output wrapped.svg
   ```
   - 在线交互式 Demo 展厅：`https://panzerleader.github.io/git-contribution-analyzer/`
   - GitHub 开源地址（Apache-2.0）：`https://github.com/PANZERLEADER/git-contribution-analyzer`

---

## 3. 中文精选周刊提报模板（阮一峰科技爱好者周刊 / HelloGitHub）

- **项目名称**：Git Contribution Analyzer (GCA)
- **项目地址**：`https://github.com/PANZERLEADER/git-contribution-analyzer`
- **在线 Demo**：`https://panzerleader.github.io/git-contribution-analyzer/`
- **一句话简介**：归开发者自己所有的本地 Git 确定性证据引擎与零依赖只读 MCP Server，一键生成防幻觉周报、Brag 成果簿、反水分年度工程画像 SVG 卡片及无排名开源发版 Spotlight。
- **推荐理由**：
  1. 解决开发者用大模型读 `git log` 写周报/简历高频产生幻觉（把未合并/已回滚提交当成果、编造性能百分比、夸大职级）的真实痛点；
  2. 工程极简克制：纯 Python 标准库手写只读 MCP 2.0 Server 与单文件零 CDN HTML/SVG 报告，支持 `uvx` 10 秒零配置体验和 `--privacy strict` 闭源强匿名模式；
  3. 明确坚持开发者自用定位，绝不做管理层代码量监控和贡献者排行榜。
