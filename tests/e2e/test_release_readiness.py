from __future__ import annotations

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

from git_contribution_analyzer import __version__

ROOT = Path(__file__).parents[2]


def test_should_ship_required_release_documentation() -> None:
    required_documents = (
        "doc/architecture/architecture.md",
        "doc/architecture/data-model.md",
        "doc/cli/cli-reference.md",
        "doc/guides/installation.md",
        "doc/guides/mcp-guide.md",
        "doc/guides/methodology.md",
        "doc/guides/privacy.md",
        "doc/testing/golden-dataset.md",
        "doc/releases/0.1.0.md",
        "doc/releases/0.2.0.md",
        "doc/releases/0.3.0.md",
        "doc/releases/0.4.0.md",
        "doc/releases/0.4.1.md",
        "doc/releases/0.5.0.md",
        "doc/releases/0.5.1.md",
        "doc/releases/0.6.0.md",
        "doc/releases/0.6.1.md",
        "doc/releases/0.7.0.md",
        "doc/releases/0.8.0.md",
        "doc/releases/0.8.1.md",
        "doc/releases/0.9.0.md",
        "doc/releases/0.9.1.md",
        "doc/releases/1.0.0.md",
        "doc/releases/1.1.0.md",
        "doc/releases/1.2.0.md",
        "doc/guides/github-actions-spotlight.md",
        "doc/guides/launch-articles-0.9.0.md",
        "doc/guides/mcp-registry-listing.md",
        "doc/zh-CN/github-actions-spotlight.md",
        "doc/zh-CN/mcp-guide.md",
        "doc/zh-CN/release-0.4.0.md",
        "doc/zh-CN/release-0.4.1.md",
        "doc/zh-CN/release-0.5.0.md",
        "doc/zh-CN/release-0.5.1.md",
        "doc/zh-CN/release-0.6.0.md",
        "doc/zh-CN/release-0.6.1.md",
        "doc/zh-CN/release-0.7.0.md",
        "doc/zh-CN/release-0.8.0.md",
        "doc/zh-CN/release-0.8.1.md",
        "doc/zh-CN/release-0.9.0.md",
        "doc/zh-CN/release-0.9.1.md",
        "doc/zh-CN/release-1.0.0.md",
        "doc/zh-CN/release-1.1.0.md",
        "doc/zh-CN/release-1.2.0.md",
        "action.yml",
        "scripts/benchmark_anti_hallucination.py",
        "packaging/mcp/server.json",
        "packaging/homebrew/git-contribution-analyzer.rb",
        "integrations/agent-skill/SKILL.md",
        "integrations/claude-plugin/.claude-plugin/plugin.json",
        "integrations/cursor/.cursor/rules/gca-anti-hallucination.mdc",
        "THIRD_PARTY_NOTICES.md",
    )

    missing = [path for path in required_documents if not (ROOT / path).is_file()]

    assert missing == []


def test_should_enforce_cross_platform_build_and_install_gates() -> None:
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert "windows-latest" in workflow
    assert "ubuntu-latest" in workflow
    assert "macos-latest" in workflow
    assert "python -m build" in workflow
    assert "python -m coverage report" in workflow
    assert "--include=" in workflow
    assert '--exclude "adapters/gui"' in workflow
    assert "--cov-fail-under=0" in workflow
    assert (
        '--omit="src/git_contribution_analyzer/adapters/gui/*,'
        'src/git_contribution_analyzer/application/facades/*"'
        in workflow
    )
    assert "python scripts/verify_wheel.py" in workflow
    assert "gui:" in workflow
    assert 'python -m pip install -e ".[dev,gui]"' in workflow
    assert "libegl1" in workflow
    assert "tests/e2e/test_gui_smoke.py" in workflow
    assert "gitleaks" in workflow.casefold()
    assert "git --redact --verbose" in workflow


def test_should_define_standalone_release_workflow() -> None:
    release_workflow = ROOT / ".github/workflows/release.yml"
    assert release_workflow.is_file()
    workflow = release_workflow.read_text(encoding="utf-8")

    assert "windows-latest" in workflow
    assert "ubuntu-latest" in workflow
    assert "macos-latest" in workflow
    assert "pyinstaller" in workflow.casefold()
    assert "pipx" in workflow.casefold()
    assert "upload-artifact" in workflow
    assert "gca-windows-x86_64.exe" in workflow
    assert "gca-linux-x86_64" in workflow
    assert "gca-macos-arm64" in workflow
    assert "gca-packages" in workflow
    assert "SHA256SUMS.txt" in workflow
    assert "gh release create" in workflow
    assert 'VERSION="${GITHUB_REF_NAME#v}"' in workflow
    assert 'ENGLISH_NOTES="doc/releases/${VERSION}.md"' in workflow
    assert 'CHINESE_NOTES="doc/zh-CN/release-${VERSION}.md"' in workflow
    assert 'python scripts/build_release_notes.py "$VERSION" "$COMBINED_NOTES"' in workflow
    assert '--notes-file "$COMBINED_NOTES"' in workflow
    assert "--notes-file doc/releases/0.1.0.md" not in workflow
    assert (ROOT / "gca.spec").is_file()
    assert (ROOT / "gca-gui.spec").is_file()
    assert "gca-gui-windows-x86_64.exe" in workflow
    assert "gca-gui-linux-x86_64" in workflow
    assert "gca-gui-macos-arm64.app.zip" in workflow
    assert "python scripts/verify_gui_standalone.py" in workflow
    assert "libegl1" in workflow
    assert "publish-pypi:" in workflow
    assert "id-token: write" in workflow
    assert "uv publish --trusted-publishing always dist/*" in workflow
    for uses_ref in re.findall(r"uses:\s+([^\s#]+)", workflow):
        assert re.fullmatch(r"actions/[A-Za-z0-9_.-]+@[0-9a-f]{40}", uses_ref), (
            f"Release workflow action must be SHA-pinned under actions/*: {uses_ref}"
        )
    assert (ROOT / "scripts/build_public_demo.py").is_file()


def test_should_build_utf8_release_notes_with_tag_pinned_language_links(
    tmp_path: Path,
) -> None:
    output = tmp_path / "release-notes.md"
    subprocess.run(
        [
            "python",
            str(ROOT / "scripts" / "build_release_notes.py"),
            "1.2.0",
            str(output),
        ],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    content = output.read_text(encoding="utf-8")

    assert "## Highlights" in content
    assert "## 核心新增" in content
    assert "\ufffd" not in content
    assert "????" not in content
    assert (
        "https://github.com/PANZERLEADER/git-contribution-analyzer/blob/"
        "v1.2.0/doc/zh-CN/release-1.2.0.md"
    ) in content


def test_release_language_links_should_be_absolute_and_tag_pinned() -> None:
    versions = (
        "0.1.0",
        "0.2.0",
        "0.3.0",
        "0.4.0",
        "0.4.1",
        "0.5.0",
        "0.5.1",
        "0.6.0",
        "0.6.1",
        "0.7.0",
        "0.8.0",
        "0.8.1",
        "0.9.0",
        "0.9.1",
        "1.0.0",
        "1.1.0",
        "1.2.0",
    )
    base = "https://github.com/PANZERLEADER/git-contribution-analyzer/blob"

    for version in versions:
        english = (ROOT / "doc" / "releases" / f"{version}.md").read_text(
            encoding="utf-8"
        )
        chinese = (ROOT / "doc" / "zh-CN" / f"release-{version}.md").read_text(
            encoding="utf-8"
        )
        chinese_ref = "0.2.0" if version == "0.1.0" else version
        assert f"{base}/v{chinese_ref}/doc/zh-CN/release-{version}.md" in english
        assert f"{base}/v{version}/doc/releases/{version}.md" in chinese


def test_should_keep_cli_standalone_free_of_gui_runtime() -> None:
    spec = (ROOT / "gca.spec").read_text(encoding="utf-8")
    verifier = (ROOT / "scripts/verify_standalone.py").read_text(encoding="utf-8")

    assert "is_core_module" in spec
    assert '"PySide6"' in spec
    assert '"shiboken6"' in spec
    assert "CArchiveReader" in verifier
    assert '("PySide6", "shiboken6")' in verifier
    assert "PROJECT_VERSION" in (ROOT / "gca-gui.spec").read_text(encoding="utf-8")


def test_should_record_current_release_in_changelog() -> None:
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    assert "## 0.2.0 - 2026-07-15" in changelog
    assert "## 0.3.0 - 2026-07-15" in changelog
    assert "## 0.4.0 - 2026-07-15" in changelog
    assert "## 0.4.1 - 2026-07-15" in changelog
    assert "## 0.5.0 - 2026-07-17" in changelog
    assert "## 0.5.1 - 2026-07-17" in changelog
    assert "## 0.6.0 - 2026-12-01" in changelog
    assert "## 0.6.1 - 2026-12-01" in changelog
    assert "## 0.7.0 - 2026-12-01" in changelog
    assert "## 0.8.0 - 2026-12-02" in changelog
    assert "## 0.8.1 - 2026-12-02" in changelog
    assert "## 0.9.0 - 2026-12-02" in changelog
    assert "## 0.9.1 - 2026-12-02" in changelog
    assert "## 1.0.0 - 2026-12-03" in changelog
    assert "## 1.1.0 - 2026-12-03" in changelog
    assert "## 1.2.0 - 2026-12-03" in changelog
    pages_workflow = ROOT / ".github/workflows/pages.yml"
    assert pages_workflow.is_file()
    pages_text = pages_workflow.read_text(encoding="utf-8")
    for uses_ref in re.findall(r"uses:\s+([^\s#]+)", pages_text):
        assert re.fullmatch(r"actions/[A-Za-z0-9_.-]+@[0-9a-f]{40}", uses_ref), (
            f"Pages workflow action must be SHA-pinned under actions/*: {uses_ref}"
        )


def test_should_not_publish_real_identity_or_machine_paths_in_documentation() -> None:
    documents = [
        ROOT / "README.md",
        ROOT / "README.zh-CN.md",
        ROOT / "CHANGELOG.md",
        ROOT / "CONTRIBUTING.md",
        ROOT / "SECURITY.md",
        ROOT / "AGENTS.md",
        ROOT / "CLAUDE.md",
        ROOT / "GEMINI.md",
        ROOT / ".github/copilot-instructions.md",
        *(ROOT / ".cursor/rules").glob("*.mdc"),
        *(ROOT / ".agents/skills").glob("*/SKILL.md"),
        *(ROOT / "doc").rglob("*.md"),
    ]
    email_pattern = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
    safe_domains = {
        "example.com",
        "example.org",
        "example.net",
        "users.noreply.github.com",
    }
    machine_path_patterns = (
        re.compile(
            r"\b[A-Za-z]:[\\/](?:Users|[A-Za-z0-9._-]*Workspace|Documents|Desktop)[\\/]",
            re.IGNORECASE,
        ),
        re.compile(r"(?<![A-Za-z0-9_])/(?:Users|home)/[A-Za-z0-9._-]+/"),
    )

    private_emails: list[tuple[Path, str]] = []
    private_paths: list[Path] = []
    for document in documents:
        if not document.is_file():
            continue
        content = document.read_text(encoding="utf-8")
        private_emails.extend(
            (document.relative_to(ROOT), match.group(0))
            for match in email_pattern.finditer(content)
            if match.group(1).casefold() not in safe_domains
        )
        if any(pattern.search(content) for pattern in machine_path_patterns):
            private_paths.append(document.relative_to(ROOT))

    assert private_emails == []
    assert private_paths == []


def test_should_maintain_single_source_multi_platform_agent_rules() -> None:
    agents = ROOT / "AGENTS.md"
    assert agents.is_file()
    agents_bytes = agents.read_bytes()
    assert len(agents_bytes) <= 24_000
    assert not agents_bytes.decode("utf-8").startswith("---")

    bridges = (
        "CLAUDE.md",
        "GEMINI.md",
        ".cursor/rules/project-rules.mdc",
        ".github/copilot-instructions.md",
    )
    for rel in bridges:
        bridge = ROOT / rel
        assert bridge.is_file(), f"Missing bridge file: {rel}"
        raw = bridge.read_bytes()
        assert len(raw) <= 1_500, f"Bridge file too large (possible rule duplication): {rel}"
        assert "AGENTS.md" in raw.decode("utf-8"), f"Bridge file must reference AGENTS.md: {rel}"

    skill_files = sorted((ROOT / ".agents/skills").glob("*/SKILL.md"))
    assert len(skill_files) >= 2
    for skill_file in skill_files:
        text = skill_file.read_text(encoding="utf-8")
        assert text.startswith("---\n")
        assert f"name: {skill_file.parent.name}" in text
        assert "description:" in text


def test_should_keep_distribution_manifests_and_docs_version_synced() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = str(pyproject["project"]["version"])
    assert version == __version__

    mcp_manifest = json.loads((ROOT / "packaging/mcp/server.json").read_text(encoding="utf-8"))
    assert mcp_manifest["version"] == version
    assert mcp_manifest["packages"][0]["version"] == version

    claude_plugin = json.loads(
        (ROOT / "integrations/claude-plugin/.claude-plugin/plugin.json").read_text(encoding="utf-8")
    )
    assert claude_plugin["version"] == version

    glama_manifest = json.loads((ROOT / "glama.json").read_text(encoding="utf-8"))
    assert glama_manifest["maintainers"]

    for rel in (
        "README.md",
        "README.zh-CN.md",
        "action.yml",
        "doc/assets/gca-overview-card.svg",
        "doc/assets/claim-audit-demo.svg",
        "doc/guides/installation.md",
        "doc/zh-CN/installation.md",
        "doc/guides/mcp-guide.md",
        "doc/zh-CN/mcp-guide.md",
        "doc/guides/mcp-registry-listing.md",
    ):
        content = (ROOT / rel).read_text(encoding="utf-8")
        assert version in content, f"Expected current version {version} in {rel}"

    formula_path = ROOT / "packaging/homebrew/git-contribution-analyzer.rb"
    formula_text = formula_path.read_text(encoding="utf-8")
    assert f"git_contribution_analyzer-{version}.tar.gz" in formula_text
    assert 'depends_on "rust" => :build' in formula_text
    assert 'resource "typer" do' in formula_text
    assert 'resource "pydantic-core" do' in formula_text
    assert 'resource "pydriller" do' not in formula_text
    assert "Development Status :: 5 - Production/Stable" in pyproject["project"]["classifiers"]

    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "render_homebrew_formula.py"), "--check"],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
