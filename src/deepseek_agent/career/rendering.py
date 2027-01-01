"""纯文本渲染：输入业务快照，不读取数据库也不改变状态。"""

from ..i18n import tr
from .domain import Json


def render_resume_draft(facts: list[Json]) -> str:
    parts = [tr("# 简历初稿"), tr("待审阅：以下内容仅整理用户确认的事实。")]
    headings = {
        "education": tr("教育背景"),
        "preference": tr("求职目标"),
        "skill": tr("技能"),
        "project": tr("项目与实践"),
    }
    for category, heading in headings.items():
        selected = [fact for fact in facts if fact["category"] == category]
        if selected:
            parts.append("## " + heading)
            parts.extend("- " + fact["statement"] for fact in selected)
    parts.append(tr("## 草稿依据（非正式简历内容）"))
    parts.extend(f"- {fact['id']} revision {fact['revision']}" for fact in facts)
    return "\n\n".join(parts)


def render_review(review: Json, evidence: list[Json]) -> str:
    state = {"draft": tr("待审阅草稿"), "accepted": tr("已接受"), "rejected": tr("已拒绝")}[review["status"]]
    parts = [
        f"# {review['title']}",
        tr("状态：{0}；简历来源：{1}", state, review['resume_id']),
        tr("岗位来源：{0}", review['job_id'] or tr("未指定")),
    ]
    if review["findings"]:
        parts.append(tr("## 有事实引用的分析（措辞仍需人工审阅）"))
        for finding in review["findings"]:
            parts.append(finding["text"])
            parts.append(tr("事实依据：") + tr("、").join(finding["evidence_fact_ids"]))
    if review["general_advice"]:
        parts.append(tr("## 一般建议与待补信息（非已确认的个人经历）"))
        parts.extend("- " + advice for advice in review["general_advice"])
    for index, change in enumerate(review["changes"], 1):
        parts.extend(
            [
                tr("## 修改 {0}", index),
                tr("原文：{0}", change['original']),
                tr("建议：{0}", change['suggested']),
                tr("理由：{0}", change['reason']),
                tr("事实依据：") + tr("、").join(change["evidence_fact_ids"]),
            ]
        )
    if evidence:
        parts.append(tr("## 确认事实与来源"))
        for fact in evidence:
            parts.extend(
                [
                    tr("{0}（revision {1}）：{2}", fact["id"], fact["revision"], fact["statement"]),
                    tr("来源：{0}；原话：{1}", fact['source_id'], fact['source_quote']),
                ]
            )
    return "\n\n".join(parts) + "\n"
