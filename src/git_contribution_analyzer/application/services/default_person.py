from __future__ import annotations

from pathlib import Path

from git_contribution_analyzer.adapters.git.local_identity import read_local_git_identity
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.domain.errors import ConfigurationError
from git_contribution_analyzer.domain.models.portfolio import PortfolioIdentityRule


def resolve_repo_default_person(repo_path: Path) -> str:
    """在未显式传 --person 时, 只读推断当前仓库本地 Git 身份."""
    identity = read_local_git_identity(repo_path)
    selector = identity.preferred_selector
    if not selector:
        raise ConfigurationError(
            "Unable to detect local Git identity; pass --person <email|name> "
            "or configure git user.email"
        )
    return selector


def _match_identity_rule(
    selector: str,
    identities: tuple[PortfolioIdentityRule, ...],
) -> PortfolioIdentityRule | None:
    target = selector.strip().lower()
    if not target:
        return None
    for rule in identities:
        if (
            rule.canonical_email.lower() == target
            or rule.canonical_name.lower() == target
            or any(
                (alias.email and alias.email.lower() == target)
                or (alias.name and alias.name.lower() == target)
                for alias in rule.aliases
            )
        ):
            return rule
    return None


def resolve_portfolio_default_person(portfolio_dir: Path) -> str:
    """在 Portfolio 场景未显式传 --person 时, 确定性推断目标身份."""
    store = FilePortfolioStore(portfolio_dir)
    manifest = store.load_manifest()
    if len(manifest.identities) == 1:
        return manifest.identities[0].canonical_email

    local_identity = read_local_git_identity(None)
    for candidate in (local_identity.email, local_identity.name):
        if candidate:
            matched = _match_identity_rule(candidate, manifest.identities)
            if matched is not None:
                return matched.canonical_email

    raise ConfigurationError(
        "Unable to infer a unique portfolio identity; pass --person <name|email> "
        "or configure a single identity in portfolio.yml"
    )
