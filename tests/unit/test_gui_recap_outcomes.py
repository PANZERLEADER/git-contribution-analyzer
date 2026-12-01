from __future__ import annotations

import subprocess
from datetime import datetime, timedelta
from pathlib import Path

from git_contribution_analyzer.application.dto.gui import ExportRequest
from git_contribution_analyzer.application.facades.gui import GuiApplicationFacade
from git_contribution_analyzer.application.use_cases.analyze_contributions import (
    analyze_contributions,
)
from git_contribution_analyzer.application.use_cases.index_repository import index_repository
from git_contribution_analyzer.application.use_cases.init_project import init_project
from git_contribution_analyzer.application.use_cases.map_identity import map_identity
from tests.helpers.git_repo_builder import GitRepoBuilder


def test_gui_facade_recap_brag_outcomes_and_html_export(tmp_path: Path) -> None:
    repo_path = tmp_path / "gui-repo"
    repo = GitRepoBuilder.create(repo_path)
    subprocess.run(["git", "-C", str(repo_path), "config", "user.name", "Alice"], check=True)
    subprocess.run(
        ["git", "-C", str(repo_path), "config", "user.email", "alice@example.com"],
        check=True,
    )

    now = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0)
    repo.commit_text(
        "src/service.py",
        "def health() -> str:\n    return 'ok'\n",
        "feat(service): add health endpoint",
        name="Alice",
        email="alice@example.com",
        authored_at=now - timedelta(hours=2),
    )

    init_project(repo_path)
    index_repository(repo_path, full_rebuild=False)
    map_identity(
        repo_path,
        name="Alice",
        email="alice@example.com",
        person_name="Alice",
        person_email="alice@example.com",
    )
    analysis = analyze_contributions(
        repo_path,
        person_selector="alice@example.com",
        llm_provider=None,
    )
    ev_id = str(analysis["evidence"][0]["id"])
    run_id = str(analysis["run"]["id"])

    facade = GuiApplicationFacade()

    # 1. HTML export from persisted run
    html_export = tmp_path / "run-export.html"
    exported = facade.export_report(
        ExportRequest(
            repository=repo_path,
            run_id=run_id,
            report_format="html",
            target=html_export,
            include_email=False,
            overwrite=True,
        )
    )
    assert exported.is_file()
    assert "<!DOCTYPE html>" in exported.read_text(encoding="utf-8")

    # 2. Outcomes CRUD through facade
    added = facade.add_outcome(
        repo_path,
        text="Reduced p99 latency by 45%",
        source="loadtest-2026.md",
        verified_by="sre-lead",
        evidence_ids=(ev_id,),
        tags=("latency",),
    )
    assert added["outcome"]["id"] == "OUT-001"
    listed = facade.list_outcomes(repo_path)
    assert listed["count"] == 1

    # 3. Recap & Brag with HTML export through facade
    recap_res = facade.generate_recap(repo_path, window="7d", export_html=True)
    assert recap_res["htmlPath"] is not None
    assert Path(recap_res["htmlPath"]).is_file()
    assert "Alice" in recap_res["markdown"]

    brag_res = facade.generate_brag(repo_path, year=now.year, export_html=True)
    assert brag_res["htmlPath"] is not None
    assert Path(brag_res["htmlPath"]).is_file()
    assert "OUT-001" in brag_res["markdown"]

    removed = facade.remove_outcome(repo_path, "OUT-001")
    assert removed["remainingOutcomes"] == 0
