from __future__ import annotations

import locale
import os
from collections.abc import Mapping

_ZH_PREFIXES = ("zh", "chinese")
_POSIX_NEUTRAL = {"c", "posix", "c.utf-8", "c.utf8"}


def _language_from_locale_tag(tag: str | None) -> str | None:
    if not tag:
        return None
    normalized = tag.strip().lower()
    if not normalized or normalized in _POSIX_NEUTRAL:
        return None
    if normalized.startswith(_ZH_PREFIXES):
        return "zh-CN"
    return "en-US"


def detect_default_language(
    *,
    env: Mapping[str, str] | None = None,
    system_locale: str | None = None,
) -> str:
    """根据环境变量与宿主系统 locale 自动选择默认输出语言 (zh-CN 或 en-US).

    优先级:
    1. 显式环境变量 `GCA_LANGUAGE` (`zh-CN` / `en-US` 等)
    2. POSIX 环境变量 `LC_ALL` / `LC_MESSAGES` / `LANG`
    3. 宿主系统 locale (`locale.getlocale()`)
    4. 无法识别或英文环境默认返回 `en-US`
    """
    source_env = os.environ if env is None else env

    explicit = source_env.get("GCA_LANGUAGE")
    if explicit is not None and explicit.strip():
        resolved = _language_from_locale_tag(explicit)
        if resolved is not None:
            return resolved

    for key in ("LC_ALL", "LC_MESSAGES", "LANG"):
        resolved = _language_from_locale_tag(source_env.get(key))
        if resolved is not None:
            return resolved

    detected_locale = system_locale
    if detected_locale is None:
        try:
            detected_locale = locale.getlocale()[0]
        except ValueError:  # pragma: no cover - defensive on broken OS locales
            detected_locale = None

    return _language_from_locale_tag(detected_locale) or "en-US"


def resolve_output_language(
    language: str | None,
    *,
    env: Mapping[str, str] | None = None,
    system_locale: str | None = None,
) -> str:
    """解析显式 `--language` 参数; 缺省或 `auto` 时按系统 locale 自动推断."""
    if language is None:
        return detect_default_language(env=env, system_locale=system_locale)
    cleaned = language.strip()
    if not cleaned or cleaned.lower() == "auto":
        return detect_default_language(env=env, system_locale=system_locale)
    return cleaned
