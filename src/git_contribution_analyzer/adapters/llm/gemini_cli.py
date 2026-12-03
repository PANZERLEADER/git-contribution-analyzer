from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from git_contribution_analyzer.adapters.llm.command_base import CommandLlmProvider
from git_contribution_analyzer.application.ports.llm import LlmTask


class GeminiCliProvider(CommandLlmProvider):
    """隔离临时目录运行的 gemini-cli 命令 Provider(不暴露仓库源码、工具与 MCP)."""

    provider_id = "gemini-cli"

    def _build_command(self, task: LlmTask, _working_directory: Path) -> tuple[str, ...]:
        del task
        return (
            self.executable,
            "--output-format",
            "json",
            "--sandbox=false",
            *self._model_arguments(),
        )

    def _extract_output(
        self, result: subprocess.CompletedProcess[str], _working_directory: Path
    ) -> str:
        try:
            payload: Any = json.loads(result.stdout)
        except (TypeError, ValueError):
            return result.stdout
        if isinstance(payload, dict):
            for key in ("response", "result", "text", "output"):
                value = payload.get(key)
                if isinstance(value, dict):
                    return json.dumps(value, ensure_ascii=False)
                if isinstance(value, str) and value.strip():
                    return value
        return result.stdout
