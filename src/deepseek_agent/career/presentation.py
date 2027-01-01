"""桌面端共用的求职分类、审阅状态和版本化证据展示。"""

from ..i18n import tr
from .domain import Json


CATEGORIES = {
    "education": "教育经历", "project": "项目经历", "skill": "技能",
    "preference": "求职偏好", "feedback": "反馈",
}


STATUS = {"draft": "待审阅", "accepted": "已接受", "rejected": "已拒绝"}


def review_status(review: Json) -> str:
    return tr(STATUS[review["status"]]) + (tr(" · 已过期") if review["stale"] else "")


def evidence_text(review: Json, facts: dict[str, Json]) -> str:
    """只显示报告实际引用的事实，不能把新修订的原话当成旧证据。"""
    lines = []
    issues = {item.get("fact_id"): item for item in review["stale_reasons"]}
    if None in issues:
        lines.append(tr("早期报告缺少完整的证据记录，请重新生成并审阅。"))
    for fact_id, revision in review["fact_revisions"].items():
        fact = facts.get(fact_id)
        issue = issues.get(fact_id)
        label = f"{fact_id} · r{revision}"
        if issue and issue["reason"] == "fact_deleted":
            lines.append(tr("{0} · 已删除", label))
        elif issue:
            lines.append(tr("{0} · 已更新至 r{1}，请重新生成报告。", label, issue['current_revision']))
        elif fact is None or fact["revision"] != revision:
            lines.append(tr("{0} · 档案已变化，请刷新后查看。", label))
        else:
            lines.append(
                tr("{0} · {1}\n{2}\n来源 {3}\n原话「{4}」", fact['fact_key'], label, fact['statement'], fact['source_id'], fact['source_quote'])
            )
    return "\n\n".join(lines) or tr("这份报告没有引用确认事实。")
