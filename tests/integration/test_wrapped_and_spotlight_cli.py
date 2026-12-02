from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import jsonschema
import yaml
from typer.testing import CliRunner

from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.application.use_cases.sync_portfolio import sync_portfolio
from git_contribution_analyzer.cli.app import app
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)

ROOT = Path(__file__).parents[2]
WRAPPED_SCHEMA = json.loads((ROOT / "schemas/wrapped/v1.json").read_text(encoding="utf-8"))
SPOTLIGHT_SCHEMA = json.loads((ROOT / "schemas/spotlight/v1.json").read_text(encoding="utf-8"))
runner = CliRunner()


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> None:
    run_env = os.environ.copy()
    if env:
        run_env.update(env)
    subprocess.run(
        ["git", *args],
        cwd=repo,
        env=run_env,
        check=True,
        capture_output=True,
        text=True,
    )


def _commit(
    repo: Path,
    rel_path: str,
    content: str,
    message: str,
    *,
    name: str,
    email: str,
    when: str,
) -> None:
    target = repo / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")
    _git(repo, "add", rel_path)
    _git(
        repo,
        "commit",
        "-m",
        message,
        env={
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": email,
            "GIT_AUTHOR_DATE": when,
            "GIT_COMMITTER_DATE": when,
        },
    )


def _build_release_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Alice Chen")
    _git(repo, "config", "user.email", "alice@example.com")

    _commit(
        repo,
        "src/core/engine.py",
        "def run() -> int:\n    return 1\n",
        "feat(core): bootstrap deterministic engine",
        name="Alice Chen",
        email="alice@example.com",
        when="2026-02-10T10:00:00+00:00",
    )
    _git(
        repo,
        "tag",
        "-a",
        "v1.0.0",
        "-m",
        "Release v1.0.0",
        env={
            "GIT_COMMITTER_NAME": "Alice Chen",
            "GIT_COMMITTER_EMAIL": "alice@example.com",
            "GIT_COMMITTER_DATE": "2026-02-11T10:00:00+00:00",
        },
    )

    _commit(
        repo,
        "src/auth/migration_001.py",
        "def migrate_schema() -> None:\n    pass\n",
        "feat(auth): add distributed token migration guard",
        name="Alice Chen",
        email="alice@example.com",
        when="2026-05-12T10:00:00+00:00",
    )
    _commit(
        repo,
        "src/cli/display.py",
        "def format_banner() -> str:\n    return 'ok'\n",
        "feat(cli): add release banner helper",
        name="Bob Li",
        email="bob@example.com",
        when="2026-05-18T10:00:00+00:00",
    )
    _git(
        repo,
        "tag",
        "-a",
        "v1.1.0",
        "-m",
        "Release v1.1.0",
        env={
            "GIT_COMMITTER_NAME": "Alice Chen",
            "GIT_COMMITTER_EMAIL": "alice@example.com",
            "GIT_COMMITTER_DATE": "2026-05-20T10:00:00+00:00",
        },
    )

    # 创建一个未合入分支提交, 验证 wrapped 与 spotlight 严格将其与已交付剥离
    _git(repo, "checkout", "-b", "feat/unmerged-experiment")
    _commit(
        repo,
        "src/experimental/draft.py",
        "DRAFT = True\n",
        "feat(exp): unmerged prototype commit",
        name="Alice Chen",
        email="alice@example.com",
        when="2026-05-25T10:00:00+00:00",
    )
    _git(repo, "checkout", "main")


def test_cli_wrapped_single_repo_public_and_strict(tmp_path: Path) -> None:
    repo = tmp_path / "secret-service"
    _build_release_repo(repo)

    # Public JSON + SVG
    svg_out = tmp_path / "wrapped-public.svg"
    res = runner.invoke(
        app,
        [
            "wrapped",
            str(repo),
            "--year",
            "2026",
            "--format",
            "svg",
            "--theme",
            "dark",
            "--output",
            str(svg_out),
            "--json",
        ],
    )
    assert res.exit_code == 0, res.output
    envelope = json.loads(res.output)
    assert envelope["command"] == "wrapped"
    report = envelope["data"]["report"]
    jsonschema.validate(report, WRAPPED_SCHEMA)
    assert report["summary"]["deliveredCommits"] == 2
    assert report["summary"]["authoredOnlyExcluded"] == 1
    assert "alice@example.com" not in json.dumps(report)
    svg_text = svg_out.read_text(encoding="utf-8")
    assert svg_text.startswith('<svg xmlns="http://www.w3.org/2000/svg"')
    assert "secret-service" in svg_text
    assert "alice@example.com" not in svg_text

    # Strict 模式 HTML + 隐私断言
    html_out = tmp_path / "wrapped-strict.html"
    strict_res = runner.invoke(
        app,
        [
            "wrapped",
            str(repo),
            "--year",
            "2026",
            "--privacy",
            "strict",
            "--display-name",
            "Backend Craftsperson",
            "--format",
            "html",
            "--output",
            str(html_out),
            "--no-auto-sync",
            "--json",
        ],
    )
    assert strict_res.exit_code == 0, strict_res.output
    strict_report = json.loads(strict_res.output)["data"]["report"]
    jsonschema.validate(strict_report, WRAPPED_SCHEMA)
    html_text = html_out.read_text(encoding="utf-8")
    assert "secret-service" not in html_text
    assert "distributed token migration" not in html_text
    assert "Backend Craftsperson" in html_text


def test_cli_portfolio_wrapped(tmp_path: Path) -> None:
    repo = tmp_path / "repos" / "payments-core"
    _build_release_repo(repo)

    portfolio_dir = tmp_path / "portfolio"
    portfolio_dir.mkdir()
    store = FilePortfolioStore(portfolio_dir)
    store.save_manifest(
        PortfolioManifest(
            name="demo-portfolio",
            repositories=(
                PortfolioRepoSpec("payments-core", "core", "../repos/payments-core", "main"),
            ),
            identities=(
                PortfolioIdentityRule(
                    canonical_name="Alice Chen",
                    canonical_email="alice@example.com",
                ),
            ),
        )
    )
    sync_portfolio(portfolio_dir)

    svg_out = tmp_path / "portfolio-wrapped.svg"
    res = runner.invoke(
        app,
        [
            "portfolio",
            "wrapped",
            str(portfolio_dir),
            "--person",
            "Alice Chen",
            "--year",
            "2026",
            "--format",
            "svg",
            "--theme",
            "light",
            "--output",
            str(svg_out),
            "--json",
        ],
    )
    assert res.exit_code == 0, res.output
    envelope = json.loads(res.output)
    assert envelope["command"] == "portfolio wrapped"
    report = envelope["data"]["report"]
    jsonschema.validate(report, WRAPPED_SCHEMA)
    assert report["reportType"] == "PORTFOLIO_WRAPPED"
    assert report["summary"]["deliveredCommits"] == 2
    assert svg_out.is_file()


def test_cli_spotlight_auto_tags_explicit_tags_and_errors(tmp_path: Path) -> None:
    repo = tmp_path / "oss-toolkit"
    _build_release_repo(repo)

    md_out = tmp_path / "spotlight.md"
    res = runner.invoke(
        app,
        [
            "spotlight",
            str(repo),
            "--language",
            "en-US",
            "--format",
            "markdown",
            "--output",
            str(md_out),
            "--json",
        ],
    )
    assert res.exit_code == 0, res.output
    envelope = json.loads(res.output)
    assert envelope["command"] == "spotlight"
    report = envelope["data"]["report"]
    jsonschema.validate(report, SPOTLIGHT_SCHEMA)
    # 自动检测 v1.0.0..v1.1.0 区间, 不含未合入分支提交
    assert report["releaseRange"]["label"] == "v1.0.0..v1.1.0"
    assert report["releaseRange"]["sinceTag"] == "v1.0.0"
    assert report["releaseRange"]["untilTag"] == "v1.1.0"
    assert report["summary"]["deliveredCommits"] == 2
    assert [c["name"] for c in report["contributors"]] == ["Alice Chen", "Bob Li"]
    md_text = md_out.read_text(encoding="utf-8")
    assert "v1.0.0..v1.1.0" in md_text
    assert "alice@example.com" not in md_text
    assert "bob@example.com" not in md_text
    assert "unmerged prototype" not in md_text

    # SVG & HTML 导出
    svg_out = tmp_path / "spotlight.svg"
    svg_res = runner.invoke(
        app,
        [
            "spotlight",
            str(repo),
            "--since-tag",
            "v1.0.0",
            "--until-tag",
            "v1.1.0",
            "--no-auto-sync",
            "--format",
            "svg",
            "--output",
            str(svg_out),
        ],
    )
    assert svg_res.exit_code == 0, svg_res.output
    assert svg_out.read_text(encoding="utf-8").startswith('<svg xmlns="http://www.w3.org/2000/svg"')

    # 互斥参数: 同时传 --since-tag 与 --since 必须报错
    conflict_res = runner.invoke(
        app,
        [
            "spotlight",
            str(repo),
            "--since-tag",
            "v1.0.0",
            "--since",
            "2026-01-01",
            "--no-auto-sync",
        ],
    )
    assert conflict_res.exit_code != 0


def test_root_composite_action_yaml_and_public_demo_bundle(tmp_path: Path) -> None:
    action_path = ROOT / "action.yml"
    assert action_path.is_file()
    action_data = yaml.safe_load(action_path.read_text(encoding="utf-8"))
    assert len(action_data["description"].strip()) < 125
    assert action_data["runs"]["using"] == "composite"
    assert "markdown-path" in action_data["outputs"]
    assert "html-path" in action_data["outputs"]
    assert "svg-path" in action_data["outputs"]
    assert "attach-to-release" in action_data["inputs"]
    # 确保外部 Action 引用均采用 40 位 SHA-pin
    setup_step = action_data["runs"]["steps"][0]
    assert setup_step["uses"].startswith("actions/setup-python@")
    sha = setup_step["uses"].split("@", maxsplit=1)[1]
    assert len(sha) == 40

    # 运行公共 Demo 脚本确认新增 Wrapped & Spotlight 产物全部通过隐私校验
    demo_dir = tmp_path / "public-demo"
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/build_public_demo.py"),
            "--output",
            str(demo_dir),
            "--language",
            "en-US",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "privacy-verified demo files" in proc.stdout
    for expected in (
        "index.html",
        "claim-audit-demo.html",
        "wrapped-public.html",
        "wrapped-public.svg",
        "wrapped-strict.svg",
        "release-spotlight.html",
        "release-spotlight.svg",
    ):
        assert (demo_dir / expected).is_file()

    # 运行防幻觉实证基准脚本确认 5/5 确定性拦截
    bench_proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/benchmark_anti_hallucination.py"),
            "--json",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    bench_data = json.loads(bench_proc.stdout)
    assert bench_data["totalCases"] == 5
    assert bench_data["blockedCount"] == 5
    assert bench_data["blockRate"] == 1.0
