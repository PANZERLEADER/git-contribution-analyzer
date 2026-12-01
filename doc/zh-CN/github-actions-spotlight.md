# 使用 GitHub Actions 生成开源发版与贡献致谢页（Spotlight）

[English](../guides/github-actions-spotlight.md)

开源项目维护者可以在 GitHub Actions 中集成 GCA，为每个版本发布或季度里程碑自动生成**可回溯证据链的离线单文件 HTML 工程摘要与贡献致谢页** —— 严守“展示工程交付透明度与致谢”的边界，绝不生成员工绩效排名，也不以提交数或代码行数衡量个人价值。

## 核心原则

- **透明致谢，而非绩效监控**：聚焦版本交付模块、风险观察项与 `EV-xxx` 证据回溯，绝不输出个人绩效打分或排名。
- **单文件零外链**：生成的交互式 HTML 报告零外部 CDN、零追踪脚本，可直接作为 GitHub Release 附件或部署至 GitHub Pages。
- **默认脱敏隐私**：默认隐藏作者原始邮箱与宿主机路径。

## 示例工作流：Release 工程摘要与致谢页

```yaml
name: Release Engineering Spotlight

on:
  release:
    types: [published]

permissions:
  contents: read

jobs:
  spotlight:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - name: Install GCA
        run: python -m pip install git-contribution-analyzer
      - name: 生成脱敏离线 HTML 版本工程摘要
        run: |
          gca init .
          gca analyze . --all --no-llm --json > /dev/null
          gca report . --run latest --format html --output release-spotlight.html
      - name: 上传 HTML 报告产物
        uses: actions/upload-artifact@v4
        with:
          name: release-spotlight-html
          path: release-spotlight.html
```

维护者可将生成的 `release-spotlight.html` 直接附在 Release 页面或发布到项目 GitHub Pages 文档站点中。
