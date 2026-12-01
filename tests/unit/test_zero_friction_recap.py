from __future__ import annotations

import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from git_contribution_analyzer.adapters.git.local_identity import (
    LocalGitIdentity,
    read_local_git_identity,
)
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.services.default_person import (
    resolve_portfolio_default_person,
    resolve_repo_default_person,
)
from git_contribution_analyzer.cli.app import app
from git_contribution_analyzer.cli.exit_codes import ExitCode
from git_contribution_analyzer.domain.errors import ConfigurationError
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)
from tests.helpers.git_repo_builder import GitRepoBuilder

runner = CliRunner()


def test_zero_friction_recap_auto_init_local_identity_and_open(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_path = tmp_path / "fresh-repo"
    repo = GitRepoBuilder.create(repo_path)
    subprocess.run(
        ["git", "-C", str(repo_path), "config", "user.name", "Alice Zero"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(repo_path), "config", "user.email", "alice-zero@example.com"],
        check=True,
    )

    now = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)
    repo.commit_text(
        "src/app.py",
        "def run() -> int:\n    return 1\n",
        "feat(core): bootstrap zero-friction recap",
        name="Alice Zero",
        email="alice-zero@example.com",
        authored_at=now - timedelta(hours=2),
    )

    # Confirm workspace is NOT initialized yet
    assert not (repo_path / ".gca").exists()

    opened_uris: list[str] = []
    monkeypatch.setattr(
        "git_contribution_analyzer.cli.app.webbrowser.open",
        lambda uri: opened_uris.append(uri) or True,
    )

    # Run with zero --person and no prior gca init, using --open
    res = runner.invoke(app, ["recap", str(repo_path), "--open"])
    assert res.exit_code == ExitCode.SUCCESS, res.output
    assert (repo_path / ".gca" / "index.sqlite").is_file()
    assert len(opened_uris) == 1
    assert opened_uris[0].startswith("file://")

    default_html = repo_path / ".gca" / "reports" / "recap-7d.html"
    assert default_html.is_file()
    html_text = default_html.read_text(encoding="utf-8")
    assert "Alice Zero" in html_text
    assert "alice-zero@example.com" not in html_text

    # Add a new commit and run zero-arg recap again to confirm incremental auto-sync picks it up
    repo.commit_text(
        "src/app.py",
        "def run() -> int:\n    return 2\n",
        "fix(core): handle edge case in recap sync",
        name="Alice Zero",
        email="alice-zero@example.com",
        authored_at=now - timedelta(hours=1),
    )
    res_json = runner.invoke(app, ["recap", str(repo_path), "--json"])
    assert res_json.exit_code == ExitCode.SUCCESS, res_json.output
    payload = json.loads(res_json.output)
    assert payload["data"]["report"]["totals"]["commits"] == 2


def test_resolve_default_person_fallbacks_and_errors(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo_path = tmp_path / "id-repo"
    GitRepoBuilder.create(repo_path)
    identity = read_local_git_identity(repo_path)
    assert identity.email is not None

    monkeypatch.setattr(
        "git_contribution_analyzer.application.services.default_person.read_local_git_identity",
        lambda _p: LocalGitIdentity(email=None, name=None),
    )
    with pytest.raises(ConfigurationError):
        resolve_repo_default_person(repo_path)

    # Ambiguous multi-identity portfolio without matching local git config
    portfolio_dir = tmp_path / "multi-id-portfolio"
    portfolio_dir.mkdir()
    store = FilePortfolioStore(portfolio_dir)
    store.save_manifest(
        PortfolioManifest(
            name="team",
            repositories=(
                PortfolioRepoSpec(
                    repo_key="r1",
                    group="core",
                    path="../id-repo",
                    target_branch="main",
                ),
            ),
            identities=(
                PortfolioIdentityRule(
                    canonical_name="Alice",
                    canonical_email="alice@example.com",
                ),
                PortfolioIdentityRule(
                    canonical_name="Bob",
                    canonical_email="bob@example.com",
                ),
            ),
        )
    )
    with pytest.raises(ConfigurationError):
        resolve_portfolio_default_person(portfolio_dir)

    # Matching local git email picks the right portfolio identity
    monkeypatch.setattr(
        "git_contribution_analyzer.application.services.default_person.read_local_git_identity",
        lambda _p: LocalGitIdentity(email="bob@example.com", name="Bob"),
    )
    assert resolve_portfolio_default_person(portfolio_dir) == "bob@example.com"
