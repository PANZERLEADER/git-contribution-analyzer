from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from git_contribution_analyzer.adapters.git.native_git import NativeGitHistory
from tests.helpers.git_repo_builder import GitRepoBuilder


def test_should_list_all_refs_with_one_git_process(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "bulk-refs"
    builder = GitRepoBuilder.create(repo)
    commit_hash = builder.commit_text("app.txt", "app\n", "feat: app")
    builder.tag("v1.0.0")
    builder.run("tag", "-a", "v2.0.0", "-m", "release v2")

    history = NativeGitHistory(repo)
    commands: list[tuple[str, ...]] = []
    original_run = history._run

    def recording_run(
        *arguments: str,
        input_bytes: bytes | None = None,
        check: bool = True,
    ) -> subprocess.CompletedProcess[bytes]:
        commands.append(arguments)
        return original_run(*arguments, input_bytes=input_bytes, check=check)

    monkeypatch.setattr(history, "_run", recording_run)

    refs = history.list_refs()
    refs_by_name = {git_ref.name: git_ref for git_ref in refs}

    assert refs_by_name["refs/heads/main"].commit_hash == commit_hash
    assert refs_by_name["refs/tags/v1.0.0"].commit_hash == commit_hash
    assert refs_by_name["refs/tags/v2.0.0"].commit_hash == commit_hash
    assert refs_by_name["refs/tags/v2.0.0"].ref_type == "TAG"
    assert sum(command[0] == "for-each-ref" for command in commands) == 1
    assert not any(command[0] == "rev-parse" for command in commands)


def test_should_resolve_reachability_and_release_tags_in_bulk(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = tmp_path / "bulk-delivery"
    builder = GitRepoBuilder.create(repo)
    first = builder.commit_text("first.txt", "first\n", "feat: first")
    builder.tag("v2.0.0")
    second = builder.commit_text("second.txt", "second\n", "feat: second")
    builder.tag("v1.0.0")
    builder.checkout("feature/unmerged", create=True)
    unmerged = builder.commit_text("feature.txt", "feature\n", "feat: feature")

    history = NativeGitHistory(repo)
    commands: list[tuple[str, ...]] = []
    original_run = history._run

    def recording_run(
        *arguments: str,
        input_bytes: bytes | None = None,
        check: bool = True,
    ) -> subprocess.CompletedProcess[bytes]:
        commands.append(arguments)
        return original_run(*arguments, input_bytes=input_bytes, check=check)

    monkeypatch.setattr(history, "_run", recording_run)

    reachable = history.reachable_commits("refs/heads/main")
    release_tags = history.first_release_tags((first, second, unmerged))

    assert reachable == frozenset((first, second))
    assert release_tags == {
        first: "refs/tags/v2.0.0",
        second: "refs/tags/v1.0.0",
    }
    assert not any(command[:2] == ("merge-base", "--is-ancestor") for command in commands)
    assert not any(command[:2] == ("tag", "--contains") for command in commands)
    assert sum(command[0] == "rev-list" for command in commands) == 2


def test_should_skip_non_commit_tags_and_discover_custom_remotes(tmp_path: Path) -> None:
    upstream = tmp_path / "upstream"
    upstream_builder = GitRepoBuilder.create(upstream)
    upstream_commit = upstream_builder.commit_text("core.py", "print('ok')\n", "feat: core")
    # 创建指向 blob 的轻量与附注标签, 模拟真实开源仓中的非 commit 标签
    blob_hash = subprocess.run(
        ["git", "-C", str(upstream), "hash-object", "-w", "core.py"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    upstream_builder.run("tag", "blob-lightweight", blob_hash)
    upstream_builder.run("tag", "-a", "blob-annotated", "-m", "blob tag", blob_hash)

    local = tmp_path / "local"
    local_builder = GitRepoBuilder.create(local)
    local_builder.commit_text("local.py", "x = 1\n", "feat: local")
    local_builder.run("remote", "add", "upstream", str(upstream))
    local_builder.run("fetch", "upstream", "--tags")

    history = NativeGitHistory(local)
    refs = history.list_refs()
    refs_by_name = {git_ref.name: git_ref for git_ref in refs}

    assert "refs/remotes/upstream/main" in refs_by_name
    assert refs_by_name["refs/remotes/upstream/main"].ref_type == "REMOTE"
    assert refs_by_name["refs/remotes/upstream/main"].commit_hash == upstream_commit
    assert "refs/tags/blob-lightweight" not in refs_by_name
    assert "refs/tags/blob-annotated" not in refs_by_name
    assert set(history.skipped_non_commit_refs) == {
        "refs/tags/blob-lightweight",
        "refs/tags/blob-annotated",
    }


def test_should_detect_shallow_clone_in_history_and_doctor(tmp_path: Path) -> None:
    from git_contribution_analyzer.application.use_cases.index_repository import index_repository
    from git_contribution_analyzer.application.use_cases.init_project import init_project
    from git_contribution_analyzer.application.use_cases.run_doctor import run_doctor

    origin = tmp_path / "origin"
    builder = GitRepoBuilder.create(origin)
    builder.commit_text("a.txt", "1\n", "feat: first")
    builder.commit_text("b.txt", "2\n", "feat: second")

    shallow_repo = tmp_path / "shallow"
    subprocess.run(
        ["git", "clone", "--depth", "1", origin.as_uri(), str(shallow_repo)],
        check=True,
        capture_output=True,
        text=True,
    )

    assert NativeGitHistory(origin).is_shallow_repository() is False
    assert NativeGitHistory(shallow_repo).is_shallow_repository() is True

    init_project(shallow_repo)
    index_result = index_repository(shallow_repo, full_rebuild=True)
    assert any("Shallow Git clone" in item for item in index_result.get("warnings", []))

    doctor_result = run_doctor(shallow_repo)
    history_check = next(
        item for item in doctor_result["checks"] if item["name"] == "history"
    )
    assert history_check["healthy"] is False
    assert "unshallow" in history_check["detail"]
    assert doctor_result["healthy"] is False
