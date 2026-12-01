from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class LocalGitIdentity:
    """从本地 Git 配置只读解析的当前开发者身份."""

    email: str | None
    name: str | None

    @property
    def preferred_selector(self) -> str | None:
        if self.email:
            return self.email
        if self.name:
            return self.name
        return None


def _read_git_config(repo_path: Path | None, key: str) -> str | None:
    cmd = ["git"]
    if repo_path is not None:
        cmd.extend(["-C", str(repo_path)])
    cmd.extend(["config", "--get", key])
    try:
        result = subprocess.run(
            cmd,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
    if result.returncode != 0:
        return None
    value = result.stdout.strip()
    return value or None


def read_local_git_identity(repo_path: Path | None = None) -> LocalGitIdentity:
    """只读读取当前仓库(含全局回退)的 git user.email 与 user.name."""
    email = _read_git_config(repo_path, "user.email")
    name = _read_git_config(repo_path, "user.name")
    return LocalGitIdentity(email=email, name=name)
