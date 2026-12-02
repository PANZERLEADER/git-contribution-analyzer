from __future__ import annotations

import os
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import text

from git_contribution_analyzer.adapters.git.native_git import NativeGitHistory
from git_contribution_analyzer.adapters.storage.sqlite.database import create_database_engine
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from tests.helpers.git_repo_builder import GitRepoBuilder


def _git(repository: Path, *arguments: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repository), *arguments],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.stdout.strip()


def test_native_git_handles_missing_gitlink_rename_binary_and_tags(tmp_path: Path) -> None:
    repo_path = tmp_path / "native-edge-cases"
    builder = GitRepoBuilder.create(repo_path)
    base = datetime(2026, 2, 1, 10, 0, tzinfo=UTC)

    c1 = builder.commit_text(
        "src/app.py",
        "def run() -> int:\n    return 1\n",
        "feat(app): bootstrap app",
        authored_at=base,
    )
    builder.tag("v1.0.0")

    # Rename file
    (repo_path / "src" / "app.py").rename(repo_path / "src" / "main.py")
    _git(repo_path, "add", "-A")
    _git(repo_path, "commit", "-m", "refactor(app): rename app to main")
    c_rename = _git(repo_path, "rev-parse", "HEAD")

    # True binary file
    (repo_path / "assets").mkdir(exist_ok=True)
    (repo_path / "assets" / "logo.bin").write_bytes(b"\x00\x01\x02\xff\xfe\x00binary")
    _git(repo_path, "add", "assets/logo.bin")
    _git(repo_path, "commit", "-m", "chore(assets): add binary logo")
    c_binary = _git(repo_path, "rev-parse", "HEAD")

    # Missing gitlink (mode 160000) without submodule object
    missing_gitlink = "0563417be973397d05b45cd2c5b415d7215161e3"
    env = os.environ.copy()
    env["GIT_INDEX_FILE"] = str(repo_path / ".git" / "index")
    subprocess.run(
        [
            "git",
            "-C",
            str(repo_path),
            "update-index",
            "--add",
            "--cacheinfo",
            f"160000,{missing_gitlink},vendor/submod",
        ],
        check=True,
        capture_output=True,
        env=env,
    )
    _git(repo_path, "commit", "-m", "chore(vendor): add submodule gitlink")
    c_gitlink = _git(repo_path, "rev-parse", "HEAD")
    builder.tag("v1.1.0")

    history = NativeGitHistory(repo_path)
    commits = {commit.hash: commit for commit in history.read_commits(history.list_commit_hashes())}

    assert commits[c1].changes[0].is_binary is False
    assert commits[c1].changes[0].insertions == 2

    assert commits[c_rename].changes[0].change_type == "RENAME"
    assert commits[c_rename].changes[0].old_path == "src/app.py"
    assert commits[c_rename].changes[0].new_path == "src/main.py"
    assert commits[c_rename].changes[0].is_binary is False

    assert commits[c_binary].changes[0].new_path == "assets/logo.bin"
    assert commits[c_binary].changes[0].is_binary is True

    assert commits[c_gitlink].changes[0].new_path == "vendor/submod"
    assert commits[c_gitlink].changes[0].is_binary is True

    first_tags = history.first_release_tags(commits.keys())
    assert first_tags[c1] == "refs/tags/v1.0.0"
    assert first_tags[c_rename] == "refs/tags/v1.1.0"
    assert first_tags[c_binary] == "refs/tags/v1.1.0"
    assert first_tags[c_gitlink] == "refs/tags/v1.1.0"


def test_index_avoids_quadratic_edge_bloat_and_compacts_on_rebuild(tmp_path: Path) -> None:
    repo_path = tmp_path / "compact-index"
    builder = GitRepoBuilder.create(repo_path)
    base = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)

    # Create a bulk commit touching 60 files (1770 logical pairs)
    for idx in range(60):
        target = repo_path / "pkg" / f"mod_{idx:02d}.py"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f"X = {idx}\n", encoding="utf-8")
    _git(repo_path, "add", "pkg")
    _git(repo_path, "commit", "-m", "feat(pkg): bulk initial module set")
    builder.commit_text(
        "pkg/mod_00.py",
        "X = 999\n",
        "fix(pkg): tweak mod 0",
        authored_at=base + timedelta(hours=1),
    )

    init_project(repo_path)
    result = index_repository(repo_path, full_rebuild=True)
    assert result["indexedCommits"] == 2
    assert result["structuralFacts"]["edgeOccurrences"] == 0

    db_path = repo_path / ".gca" / "index.sqlite"
    assert db_path.stat().st_size < 1_000_000

    engine = create_database_engine(db_path)
    try:
        with engine.connect() as conn:
            edge_sum = conn.execute(
                text("SELECT COALESCE(SUM(edge_count), 0) FROM structural_commit_facts")
            ).scalar_one()
            materialized_edges = conn.execute(
                text("SELECT COUNT(*) FROM structural_edge_occurrences")
            ).scalar_one()
            file_occurrences = conn.execute(
                text("SELECT COUNT(*) FROM structural_file_occurrences")
            ).scalar_one()
    finally:
        engine.dispose()

    assert edge_sum == 60 * 59 // 2
    assert materialized_edges == 0
    assert file_occurrences == 61
