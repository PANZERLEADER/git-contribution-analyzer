---
name: schema-and-migration-change
description: >-
  当需要修改 SQLite 表结构、编写新的 Alembic 迁移脚本，或新增/演进 schemas/ 下的版本化 JSON Schema 契约时使用本技能。
---

# SQLite 迁移与 JSON Schema 演进流程

## 适用场景

- 修改持久化模型或新增 SQLite 表/列/索引。
- 新增或升级 `schemas/` 下的报告、状态、结构基线或评估 JSON Schema。
- 调整 `index`/`sync`/`status`/`doctor` 的工作区读写逻辑。

## 执行步骤

1. **确认向后兼容边界**
   - 阅读 `doc/architecture/data-model.md` 与受影响的 `schemas/<domain>/` 现有版本文件。
   - **禁止破坏性修改既有版本 Schema**：不兼容字段变更必须发布新版本号（如 `v2`），并保留旧版本运行记录的只读回放能力。
   - **增量迁移原则**：SQLite 迁移脚本必须以增量方式兼容 `0.2.0`–`0.5.x` 既有 `.gca/index.sqlite`，确保用户运行 `status`/`doctor`/`sync`/`index` 时自动完成迁移，无需重新执行 `gca init`。

2. **实现迁移与领域映射**
   - 在 `src/git_contribution_analyzer/adapters/storage/sqlite/migrations/versions/` 新增增量迁移，不要篡改已发布历史迁移脚本。
   - 确认全量 `index` 与增量 `sync` 不会重置已确认身份或活跃可逆合并事件（`ALIAS_MAP`）。
   - 保持 `domain` 与 `application` 层不直接耦合 SQLite 实现细节。

3. **同步文档与契约测试**
   - 同步更新 `doc/architecture/data-model.md` 与 `doc/zh-CN/data-model.md`。
   - 补充覆盖旧版工作区升级、身份合并保留及 `jsonschema` 契约校验的单元测试与集成测试。

4. **交付前验证**
   - 运行 `ruff check .`、`mypy src` 与受影响的 `tests/unit/`、`tests/integration/` 及 `tests/e2e/test_release_readiness.py`。
   - 确认无遗留临时 `.sqlite` 或 `.gca/` 文件进入 `git status`。
