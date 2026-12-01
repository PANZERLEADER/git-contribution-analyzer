---
name: release-readiness-check
description: >-
  当准备发布 GCA 新版本、修改打包配置（pyproject.toml / gca.spec / gca-gui.spec）、更新发布说明或执行发版前全量门禁验收时使用本技能。
---

# 发版前质量、打包与隐私就绪检查

## 适用场景

- 准备新版本 Tag 与 GitHub Release。
- 调整 `pyproject.toml`、`gca.spec`、`gca-gui.spec`、`.github/workflows/release.yml` 或 `scripts/build_release_notes.py`。
- 合并重大特性或依赖大版本升级前的最终回归验收。

## 执行步骤

1. **版本与双语发布说明核对**
   - 核对 `pyproject.toml` 版本号、`CHANGELOG.md`、`doc/releases/<version>.md` 与 `doc/zh-CN/release-<version>.md` 一致。
   - 确认发布说明中的双语互链使用 tag-pinned 绝对链接，且 UTF-8 编码无损坏字符（可用 `scripts/build_release_notes.py` 校验）。

2. **执行静态检查、测试与覆盖率门禁**
   ```powershell
   .\.venv\Scripts\python.exe -m ruff check .
   .\.venv\Scripts\python.exe -m mypy src
   $env:QT_QPA_PLATFORM = "offscreen"
   $env:QT_QUICK_BACKEND = "software"
   .\.venv\Scripts\python.exe -m pytest --cov=git_contribution_analyzer --cov-report=term-missing
   ```
   - 核对核心总覆盖率 ≥ `80%`，`application` + `domain`（不含 `facades`）覆盖率 ≥ `90%`。

3. **执行打包隔离与发布就绪门禁**
   ```powershell
   .\.venv\Scripts\python.exe -m pytest tests/e2e/test_release_readiness.py
   .\.venv\Scripts\python.exe -m build
   .\.venv\Scripts\python.exe scripts/verify_wheel.py
   ```
   - 若涉及 PyInstaller 独立包变更，确认 `gca` CLI 产物通过 `scripts/verify_standalone.py`（零 `PySide6`/`shiboken6`/QML 混入），GUI 产物通过 `scripts/verify_gui_standalone.py`。

4. **隐私与工作区洁净度复检**
   - 确认 `test_should_not_publish_real_identity_or_machine_paths_in_documentation` 与 `test_should_maintain_single_source_multi_platform_agent_rules` 全部通过。
   - 检查 `git status`，确保 `.gca/`、`.codegraph/`、`.understand-anything/`、`.env`、`dist/`、`build/` 均未进入暂存区，且本地/CI `gitleaks` 扫描无告警。
