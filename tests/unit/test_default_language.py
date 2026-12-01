from __future__ import annotations

from git_contribution_analyzer.application.services.default_language import (
    detect_default_language,
    resolve_output_language,
)


def test_detect_default_language_honors_gca_language_override() -> None:
    assert detect_default_language(env={"GCA_LANGUAGE": "zh-CN"}, system_locale="en_US") == "zh-CN"
    assert detect_default_language(env={"GCA_LANGUAGE": "en-US"}, system_locale="zh_CN") == "en-US"
    assert (
        detect_default_language(env={"GCA_LANGUAGE": "Chinese_China"}, system_locale="en_US")
        == "zh-CN"
    )


def test_detect_default_language_uses_posix_env_vars_before_system_locale() -> None:
    assert detect_default_language(env={"LC_ALL": "zh_CN.UTF-8"}, system_locale="en_US") == "zh-CN"
    assert (
        detect_default_language(env={"LC_ALL": "C", "LANG": "en_US.UTF-8"}, system_locale="zh_CN")
        == "en-US"
    )
    assert (
        detect_default_language(env={"LC_MESSAGES": "zh_TW.UTF-8"}, system_locale="en_US")
        == "zh-CN"
    )


def test_detect_default_language_falls_back_to_system_locale_and_defaults_to_english() -> None:
    assert detect_default_language(env={}, system_locale="Chinese (Simplified)_China") == "zh-CN"
    assert detect_default_language(env={}, system_locale="zh_CN") == "zh-CN"
    assert detect_default_language(env={}, system_locale="en_US") == "en-US"
    assert detect_default_language(env={}, system_locale="POSIX") == "en-US"
    assert detect_default_language(env={}, system_locale="") == "en-US"


def test_resolve_output_language_supports_explicit_none_and_auto() -> None:
    assert resolve_output_language("zh-CN", env={}, system_locale="en_US") == "zh-CN"
    assert resolve_output_language("en-US", env={}, system_locale="zh_CN") == "en-US"
    assert resolve_output_language(None, env={}, system_locale="en_US") == "en-US"
    assert resolve_output_language("auto", env={}, system_locale="zh_CN") == "zh-CN"
    assert resolve_output_language("  ", env={}, system_locale="en_US") == "en-US"
