from __future__ import annotations

from git_contribution_analyzer.application.services.default_language import resolve_output_language

SUPPORTED_UI_LANGUAGES = ("auto", "zh-CN", "en-US")

_ZH_CN_TRANSLATIONS: dict[str, str] = {
    "Git Contribution Analyzer": "Git 贡献分析器",
    "Overview": "总览",
    "Portfolio": "多仓组合",
    "Structure": "结构观察",
    "Assessment": "工作评估",
    "Trends": "周期趋势",
    "People": "人员与身份",
    "Work items": "工作项",
    "Runs": "运行记录",
    "Resume": "简历生成",
    "Recap & Brag": "复盘与成果簿",
    "Outcomes": "核验成果",
    "Claim Audit": "声明审计",
    "Wrapped & Spotlight": "画像与发版聚焦",
    "Settings": "设置",
    "Sync": "同步",
    "Open": "打开",
    "Open repository": "打开仓库",
    "Open Git repository": "打开 Git 仓库",
    "Open portfolio": "打开多仓目录",
    "Open Portfolio directory": "选择多仓 Portfolio 目录",
    "Choose repository": "选择仓库",
    "Choose portfolio": "选择多仓目录",
    "Cancel": "取消",
    "No repository open": "尚未打开 Git 仓库",
    "Recent repositories": "最近打开的仓库",
    "Recent portfolios": "最近打开的多仓目录",
    "Clear recent repositories": "清空最近仓库记录",
    "Commits": "提交数",
    "People count": "人员数",
    "Unresolved": "待确认身份",
    "Index": "索引状态",
    "Initialize": "初始化工作区",
    "Rebuild index": "重建索引",
    "Doctor": "健康诊断",
    "Providers": "模型 Provider",
    "Refresh": "刷新",
    "Test selected": "测试当前 Provider",
    "Selected": "已选中",
    "Available": "可用",
    "Local": "本地运行",
    "Remote": "远程接口",
    "API key required": "需要 API Key",
    "No API key": "无需 API Key",
    "Interface language": "界面语言",
    "Follow system (Auto)": "跟随系统 (自动)",
    "Simplified Chinese (zh-CN)": "简体中文 (zh-CN)",
    "English (en-US)": "English (en-US)",
    "Multi-Repository Portfolio": "多仓组合工作台 (Portfolio)",
    "No portfolio open": "尚未打开 Portfolio 多仓目录",
    "Sync Portfolio": "并发同步全部仓库",
    "Assess Portfolio": "执行跨仓评估",
    "Generate Portfolio Resume": "生成跨仓简历",
    "Verify Citations": "校验跨仓引用",
    "Open HTML Preview": "打开离线 HTML 预览",
    "Person selector (name or email)": "目标人员 (姓名或邮箱)",
    "Target role": "目标岗位",
    "Language": "输出语言",
    "Style": "表述风格",
    "Resume markdown file (optional)": "待校验简历 Markdown 路径 (可选)",
    "Configured repositories": "已配置仓库列表",
    "Portfolio output": "多仓执行结果与报告摘要",
    "Export report": "导出报告",
    "Dismiss error": "关闭错误提示",
    "Open overview": "返回总览",
}


def normalize_ui_language(language: str | None) -> str:
    raw = (language or "").strip()
    if not raw or raw.casefold() == "auto":
        return "auto"
    lowered = raw.replace("_", "-").casefold()
    if lowered.startswith("zh"):
        return "zh-CN"
    if lowered.startswith("en"):
        return "en-US"
    raise ValueError(f"Unsupported UI language: {language}")


def resolve_effective_ui_language(configured: str | None) -> str:
    normalized = normalize_ui_language(configured)
    if normalized != "auto":
        return normalized
    return resolve_output_language(None)


def translate_ui(text: str, language: str) -> str:
    if language.casefold().startswith("zh"):
        return _ZH_CN_TRANSLATIONS.get(text, text)
    return text
