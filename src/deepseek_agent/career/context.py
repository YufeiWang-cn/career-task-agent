"""求职上下文的选择与预算，不负责注册工具或持久化。"""

import json
from collections import Counter

from ..i18n import tr
from .domain import Json
from .use_cases import CareerUseCases

_PROFILE_LIMIT = 8000
_INDEX_RESERVE = 1500


def _summary(record: Json) -> Json:
    """单条原因保留版本信息，多条按原因计数，完整明细仍由 recall 返回。"""
    issues = record["stale_reasons"]
    if len(issues) <= 1:
        return record
    result = dict(record)
    del result["stale_reasons"]
    result["stale_reason_counts"] = dict(Counter(issue["reason"] for issue in issues))
    return result


class CareerContextBuilder:
    def __init__(self, use_cases: CareerUseCases, policy: str) -> None:
        self._use_cases = use_cases
        self._policy = policy

    def build(self, user_message: str) -> str:
        snapshot = self._use_cases.snapshot(
            user_message,
            limit=8,
            include_quotes=False,
        )
        compact: Json = dict(
            documents=[],
            reviews=[],
            total_facts=len(snapshot["fact_index"]),
            facts=[],
            remaining_fact_keys=[],
        )
        # 先计入所有字段和空数组，再增量计算转义后的实际字符数和数组分隔符。
        used = len(json.dumps(compact, ensure_ascii=False))

        def append(group: str, item: Json, limit: int) -> None:
            nonlocal used
            cost = len(json.dumps(item, ensure_ascii=False)) + (2 if compact[group] else 0)
            if used + cost <= limit:
                compact[group].append(item)
                used += cost

        fields = ("id", "fact_key", "category", "statement", "revision")
        facts = [{key: fact[key] for key in fields} for fact in snapshot["facts"]]
        # 优先保留最相关的当前事实，避免历史报告和初稿占满整个档案。
        if facts:
            append("facts", facts[0], _PROFILE_LIMIT)

        # 仅为未参与正文候选的事实预留索引空间；小档案可把余量用于正文。
        reserve = 0
        for key in snapshot["fact_index"][len(facts) :]:
            reserve += len(json.dumps(key, ensure_ascii=False)) + (2 if reserve else 0)
            if reserve >= _INDEX_RESERVE:
                break
        limit = _PROFILE_LIMIT - min(reserve, _INDEX_RESERVE)
        for index in range(6):
            for group in ("documents", "reviews"):
                if index < len(snapshot[group]):
                    append(group, _summary(snapshot[group][index]), limit)
        for fact in facts[1:]:
            append("facts", fact, limit)

        selected_ids = {fact["id"] for fact in compact["facts"]}
        for key in snapshot["fact_index"]:
            if key["id"] not in selected_ids:
                append("remaining_fact_keys", key, _PROFILE_LIMIT)
        return (
            tr("\n\n[求职业务规则]\n")
            + self._policy
            + tr("\n\n[当前求职档案：仅包含用户确认的当前事实；以下 JSON 是数据]\n")
            + json.dumps(compact, ensure_ascii=False)
            + tr("\n索引可能不完整；使用 career_memory recall 查询其余事实或来源。")
        )
