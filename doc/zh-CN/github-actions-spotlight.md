# 使用 GitHub Actions 生成开源发版与贡献致谢页（Spotlight）

[English](../guides/github-actions-spotlight.md)

开源项目维护者可以直接使用 GCA 仓库内置的 **开箱即用 GitHub Composite Action（`action.yml`）**
或 `gca spotlight` 命令，为每次版本发布自动生成**可回溯证据链的 Markdown 发版摘要、1200×630
SVG 发版卡片与零外链离线交互式 HTML 报告** —— 严守“透明致谢，绝不排名”红线，绝不输出个人绩效打分或提交量排行榜。

## 核心原则

- **透明致谢，而非绩效监控**：聚焦版本区间内的已交付里程碑（`LANDED` / `RELEASED`）、触及模块与
  `EV-xxx` 证据回溯；贡献者致谢严格按字母序排列，绝无个人得分或座次排名。
- **单文件零外链**：生成的 HTML 与 SVG 卡片零外部 CDN、零字体外链、零追踪脚本，可直接附在 GitHub Release
  或部署到 GitHub Pages。
- **默认脱敏隐私**：默认隐藏作者原始邮箱与宿主机路径。

## 5 行配置接入官方 Composite Action

在仓库新增 `.github/workflows/release-spotlight.yml`：

```yaml
name: Release Engineering Spotlight

on:
  release:
    types: [published]
  workflow_dispatch:

permissions:
  contents: write  # 若 attach-to-release 为 false，只需 contents: read

jobs:
  spotlight:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - name: 生成开源发版工程聚焦与致谢
        id: spotlight
        uses: PANZERLEADER/git-contribution-analyzer@main
        with:
          language: zh-CN
          theme: dark
          write-step-summary: "true"
          attach-to-release: "true"
      - name: 上传 Spotlight 构建产物
        uses: actions/upload-artifact@v4
        with:
          name: release-spotlight
          path: dist/release-spotlight
```

未显式传入 `since-tag` / `until-tag` 时，`gca spotlight` 会自动检测最近两个 Release Tag 区间
（`prev_tag..latest_tag`）。开启 `attach-to-release: "true"` 后，Action 会自动将离线
`spotlight.html` 与 `spotlight.svg` 附到对应 GitHub Release 资产中，并将 Markdown 摘要写入
`$GITHUB_STEP_SUMMARY`。

## 本地 CLI 用法

```bash
# 自动对比最近两个 Release Tag 并输出发版 Markdown 摘要
gca spotlight .

# 指定显式 Tag 区间并导出 SVG 发版卡片或直接打开交互式 HTML
gca spotlight . --since-tag v0.8.0 --until-tag v0.8.1 --format svg --output spotlight.svg
gca spotlight . --since-tag v0.8.0 --until-tag v0.8.1 --format html --open
```

## Action 主要输入参数

| 参数 | 默认值 | 说明 |
|---|---|---|
| `repository-path` | `.` | 检出的 Git 仓库目录（必须配置 `fetch-depth: 0`） |
| `since-tag` / `until-tag` | 自动检测 | 显式 Tag 区间（缺省时自动对比最近两个 Release Tag） |
| `since` / `until` | `""` | 可选 ISO 时间区间（与 Tag 参数互斥） |
| `max-highlights` | `12` | 最多展示的核心工程亮点数量 |
| `language` | `en-US` | 输出语言：`en-US` 或 `zh-CN` |
| `theme` | `dark` | SVG 卡片主题：`dark` 或 `light` |
| `output-dir` | `dist/release-spotlight` | 生成 `spotlight.{md,html,svg,json}` 的输出目录 |
| `write-step-summary` | `"true"` | 自动将 Markdown 摘要写入 `$GITHUB_STEP_SUMMARY` |
| `attach-to-release` | `"false"` | 在 tag/release 触发时自动上传 `spotlight.html` 和 `spotlight.svg` 至 Release |
