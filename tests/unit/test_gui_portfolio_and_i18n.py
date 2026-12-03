from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QCoreApplication

from git_contribution_analyzer.adapters.gui.controller import GuiController
from git_contribution_analyzer.adapters.gui.i18n import (
    normalize_ui_language,
    resolve_effective_ui_language,
    translate_ui,
)
from git_contribution_analyzer.adapters.gui.settings import GuiSettings
from git_contribution_analyzer.adapters.workspace.portfolio_workspace import FilePortfolioStore
from git_contribution_analyzer.domain.models.portfolio import (
    PortfolioIdentityAlias,
    PortfolioIdentityRule,
    PortfolioManifest,
    PortfolioRepoSpec,
)
from tests.helpers.portfolio_fixture import build_golden_portfolio


def _ensure_qt_app() -> QCoreApplication:
    app = QCoreApplication.instance()
    if app is None:
        app = QCoreApplication([])
    return app


def _drain_events(controller: GuiController, timeout_seconds: float = 15.0) -> None:
    import time

    app = _ensure_qt_app()
    deadline = time.monotonic() + timeout_seconds
    while controller.busy and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def test_gui_i18n_and_settings_persistence(tmp_path: Path) -> None:
    assert normalize_ui_language("auto") == "auto"
    assert normalize_ui_language("zh_CN") == "zh-CN"
    assert normalize_ui_language("en") == "en-US"
    with pytest.raises(ValueError, match="Unsupported UI language"):
        normalize_ui_language("fr-FR")

    assert resolve_effective_ui_language("zh-CN") == "zh-CN"
    assert resolve_effective_ui_language("en-US") == "en-US"
    assert translate_ui("Portfolio", "zh-CN") == "多仓组合"
    assert translate_ui("Portfolio", "en-US") == "Portfolio"
    assert translate_ui("Unmapped label", "zh-CN") == "Unmapped label"

    settings = GuiSettings(tmp_path / "gui.ini")
    assert settings.language() == "auto"
    settings.set_language("zh-CN")
    assert settings.language() == "zh-CN"

    portfolio_dir = tmp_path / "my-portfolio"
    portfolio_dir.mkdir()
    settings.remember_portfolio(portfolio_dir)
    assert settings.recent_portfolios() == [str(portfolio_dir.resolve())]
    settings.clear_recent_portfolios()
    assert settings.recent_portfolios() == []


def test_gui_controller_portfolio_workflow_and_language_switch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _ensure_qt_app()
    fixture = build_golden_portfolio(tmp_path)
    portfolio_dir = fixture.portfolio_dir
    FilePortfolioStore(portfolio_dir).save_manifest(
        PortfolioManifest(
            name="gui-portfolio",
            repositories=(
                PortfolioRepoSpec("platform-api", "core-platform", "../repos/platform-api", "main"),
            ),
            identities=(
                PortfolioIdentityRule(
                    canonical_name="Alice",
                    canonical_email="alice@example.com",
                    aliases=(PortfolioIdentityAlias(email="alice-personal@example.org"),),
                ),
            ),
        )
    )

    settings = GuiSettings(tmp_path / "controller.ini")
    controller = GuiController(settings=settings)
    try:
        # 语言实时切换与翻译
        controller.setUiLanguage("zh-CN")
        assert controller.uiLanguage == "zh-CN"
        assert controller.effectiveUiLanguage == "zh-CN"
        assert controller.translate("Overview", controller.effectiveUiLanguage) == "总览"

        # 未打开 Portfolio 时操作应返回可读错误
        controller.syncPortfolio(False, 2)
        assert "portfolio.yml" in controller.errorMessage

        # 打开并同步 Portfolio
        controller.openPortfolio(str(portfolio_dir))
        _drain_events(controller)
        assert controller.errorMessage == ""
        assert controller.portfolioPath == str(portfolio_dir.resolve())
        assert controller.portfolioName == "gui-portfolio"
        assert "gui-portfolio" in controller.portfolioSummary
        assert controller.portfolioReposModel.rowCount() == 1

        controller.syncPortfolio(False, 1)
        _drain_events(controller)
        assert controller.errorMessage == ""
        assert "platform-api" in controller.portfolioOutput

        # 跨仓评估并生成离线 HTML
        controller.assessPortfolio({"person": "Alice", "language": "zh-CN", "openHtml": False})
        _drain_events(controller)
        assert controller.errorMessage == ""
        assert Path(controller.lastPortfolioHtmlPath).is_file()
        parsed = json.loads(controller.portfolioOutput)
        assert parsed["reportType"] == "PORTFOLIO_SUMMARY"

        # 跨仓简历生成
        controller.generatePortfolioResume(
            {
                "person": "Alice",
                "targetRole": "Backend Engineer",
                "language": "zh-CN",
                "style": "star",
                "openHtml": False,
            }
        )
        _drain_events(controller)
        assert controller.errorMessage == ""
        assert Path(controller.lastPortfolioHtmlPath).is_file()
        assert "platform-api:" in controller.portfolioOutput

        # 跨仓验证
        controller.verifyPortfolio({"runId": "latest"})
        _drain_events(controller)
        assert controller.errorMessage == ""
        verified = json.loads(controller.portfolioOutput)
        assert verified["ok"] is True
    finally:
        controller.shutdown()
