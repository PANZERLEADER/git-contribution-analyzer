from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_FORMULA = ROOT / "packaging" / "homebrew" / "git-contribution-analyzer.rb"
PYPROJECT_PATH = ROOT / "pyproject.toml"
UV_LOCK_PATH = ROOT / "uv.lock"

_WINDOWS_ONLY_MARKERS = ("sys_platform == 'win32'", 'sys_platform == "win32"', "os_name == 'nt'")


def _is_windows_only(marker: str | None) -> bool:
    if not marker:
        return False
    normalized = marker.strip()
    return any(token in normalized for token in _WINDOWS_ONLY_MARKERS)


def _extract_existing_sha256(formula_path: Path) -> str:
    if not formula_path.is_file():
        return "REPLACE_WITH_PYPI_SDIST_SHA256"
    text = formula_path.read_text(encoding="utf-8")
    # 顶层 sha256 出现在第一个 resource 块之前
    header = text.split('  resource "', maxsplit=1)[0]
    match = re.search(r'^\s*sha256\s+"([^"]+)"', header, flags=re.MULTILINE)
    return match.group(1) if match else "REPLACE_WITH_PYPI_SDIST_SHA256"


def _strip_sha256_prefix(raw_hash: str) -> str:
    return raw_hash.removeprefix("sha256:")


def _resolve_resource_artifact(pkg: dict[str, Any]) -> tuple[str, str]:
    sdist = pkg.get("sdist")
    if isinstance(sdist, dict) and sdist.get("url") and sdist.get("hash"):
        return str(sdist["url"]), _strip_sha256_prefix(str(sdist["hash"]))

    wheels = pkg.get("wheels") or []
    for wheel in wheels:
        url = str(wheel.get("url", ""))
        raw_hash = str(wheel.get("hash", ""))
        if url.endswith("-py3-none-any.whl") and raw_hash:
            return url, _strip_sha256_prefix(raw_hash)

    raise RuntimeError(
        f"Package {pkg.get('name')!r} has neither an sdist nor a pure-python py3-none-any wheel "
        "in uv.lock."
    )


def collect_runtime_resources(lock_path: Path = UV_LOCK_PATH) -> list[tuple[str, str, str]]:
    lock_data = tomllib.loads(lock_path.read_text(encoding="utf-8"))
    packages: dict[str, dict[str, Any]] = {}
    for entry in lock_data.get("package", []):
        name = str(entry["name"])
        packages[name] = entry

    root = packages.get("git-contribution-analyzer")
    if root is None:
        raise RuntimeError("Root package 'git-contribution-analyzer' not found in uv.lock")

    visited: set[str] = set()
    queue: list[str] = []
    for dep in root.get("dependencies", []):
        if not _is_windows_only(dep.get("marker")):
            queue.append(str(dep["name"]))

    while queue:
        current = queue.pop(0)
        if current in visited:
            continue
        visited.add(current)
        pkg = packages.get(current)
        if pkg is None:
            continue
        for dep in pkg.get("dependencies", []):
            if _is_windows_only(dep.get("marker")):
                continue
            dep_name = str(dep["name"])
            if dep_name not in visited:
                queue.append(dep_name)

    resources: list[tuple[str, str, str]] = []
    for name in sorted(visited):
        url, sha256 = _resolve_resource_artifact(packages[name])
        resources.append((name, url, sha256))
    return resources


def render_formula(*, version: str, sdist_sha256: str, lock_path: Path = UV_LOCK_PATH) -> str:
    resources = collect_runtime_resources(lock_path)
    needs_rust = any(name == "pydantic-core" for name, _, _ in resources)

    lines = [
        "# Homebrew Formula template for PANZERLEADER/homebrew-tap",
        f"# Generated deterministically from pyproject.toml & uv.lock for v{version}.",
        "# Regenerate after dependency or version updates via:",
        "#   python scripts/render_homebrew_formula.py --write",
        f"# After publishing v{version} to GitHub Releases / PyPI:",
        "#   1. Copy this file to Formula/git-contribution-analyzer.rb in",
        "#      PANZERLEADER/homebrew-tap.",
        "#   2. Users install with: brew install PANZERLEADER/tap/git-contribution-analyzer",
        "",
        "class GitContributionAnalyzer < Formula",
        "  include Language::Python::Virtualenv",
        "",
        '  desc "Local-first deterministic Git evidence engine, Wrapped cards & MCP server"',
        '  homepage "https://github.com/PANZERLEADER/git-contribution-analyzer"',
        f'  url "https://files.pythonhosted.org/packages/source/g/git-contribution-analyzer/'
        f'git_contribution_analyzer-{version}.tar.gz"',
        f'  sha256 "{sdist_sha256}"',
        '  license "Apache-2.0"',
        "",
    ]
    if needs_rust:
        lines.append('  depends_on "rust" => :build')
    lines.append('  depends_on "python@3.12"')
    lines.append("")

    for name, url, sha256 in resources:
        lines.extend(
            [
                f'  resource "{name}" do',
                f'    url "{url}"',
                f'    sha256 "{sha256}"',
                "  end",
                "",
            ]
        )

    lines.extend(
        [
            "  def install",
            "    virtualenv_install_with_resources",
            "  end",
            "",
            "  test do",
            f'    assert_match "{version}", shell_output("#{{bin}}/gca --version")',
            "  end",
            "end",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render or verify packaging/homebrew/git-contribution-analyzer.rb from uv.lock."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_FORMULA,
        help="Target Homebrew formula path.",
    )
    parser.add_argument(
        "--sha256",
        default=None,
        help="Explicit PyPI sdist SHA-256 for GCA (defaults to existing value).",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write rendered formula to --output.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify that --output matches rendered formula (exit non-zero on drift).",
    )
    args = parser.parse_args(argv)

    pyproject = tomllib.loads(PYPROJECT_PATH.read_text(encoding="utf-8"))
    version = str(pyproject["project"]["version"])
    sdist_sha256 = args.sha256 or _extract_existing_sha256(args.output)
    rendered = render_formula(version=version, sdist_sha256=sdist_sha256)

    if args.write:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8", newline="\n")
        print(f"Wrote {args.output} ({version}, {len(collect_runtime_resources())} resources)")
        return 0

    if args.check:
        if not args.output.is_file():
            print(f"Missing formula file: {args.output}", file=sys.stderr)
            return 1
        current = args.output.read_text(encoding="utf-8").replace("\r\n", "\n")
        if current != rendered:
            print(
                f"Formula drift detected in {args.output}. "
                "Run `python scripts/render_homebrew_formula.py --write`.",
                file=sys.stderr,
            )
            return 1
        print(f"Formula OK: {args.output}")
        return 0

    sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
