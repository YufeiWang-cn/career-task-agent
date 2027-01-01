"""搜索摘要的质量筛选与跨范围去重，不访问网络或读取工具运行状态。"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping, Sequence
from urllib.parse import urlsplit

from ..i18n import tr
from .base import JsonObject, ToolExecutionError
from .web_sources import (
    PublicWebUrlError,
    hostname_matches_any,
    normalize_public_web_url,
    source_id_for_url,
)


MAX_RESULT_TITLE_LENGTH = 300
MAX_RESULT_CONTENT_LENGTH = 1_500
MAX_PUBLISHED_DATE_LENGTH = 100
MAX_PROVIDER_ID_LENGTH = 200
WEAK_MATCH_SCORE_THRESHOLD = 0.5
LATIN_QUERY_TOKEN_PATTERN = re.compile(r"[a-z][a-z0-9.+#-]{2,}", re.IGNORECASE)
CJK_QUERY_RUN_PATTERN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]{2,}")
ENGLISH_QUERY_STOP_WORDS = frozenset(
    {
        "about",
        "best",
        "current",
        "find",
        "latest",
        "month",
        "news",
        "recent",
        "recommend",
        "recommendation",
        "search",
        "this",
        "today",
        "update",
        "what",
        "when",
        "where",
        "which",
    }
)
CJK_QUERY_STOP_BIGRAMS = frozenset(
    {
        "今天",
        "今日",
        "什么",
        "介绍",
        "值得",
        "信息",
        "关于",
        "动态",
        "如何",
        "推荐",
        "搜索",
        "新闻",
        "最新",
        "本周",
        "本月",
        "消息",
        "现在",
        "目前",
        "近期",
    }
)


def normalize_search_results(
    response: JsonObject,
    *,
    query: str,
    topic: str,
    time_range: str | None,
    max_results: int,
    requested_scope: str,
    minimum_score: float,
    allowed_domains: Sequence[str],
    excluded_domains: Sequence[str],
) -> JsonObject:
    """校验单路候选，按提供方顺序保留合格来源并统计被过滤的原因。"""
    raw_results = response.get("results")
    if not isinstance(raw_results, list):
        raise ToolExecutionError(tr("Tavily 响应缺少有效的 results。"))

    results: list[JsonObject] = []
    seen_domains: set[str] = set()
    seen_titles: set[str] = set()
    seen_contents: set[str] = set()
    filter_reasons: dict[str, int] = {}
    limit_discarded_count = 0
    query_anchors = _query_anchors(query)

    def reject(reason: str) -> None:
        filter_reasons[reason] = filter_reasons.get(reason, 0) + 1

    for item in raw_results:
        if not isinstance(item, dict):
            reject("invalid_item")
            continue
        title = item.get("title")
        url = item.get("url")
        content = item.get("content", "")
        if not isinstance(title, str) or not isinstance(url, str):
            reject("invalid_title_or_url")
            continue
        try:
            normalized_url = normalize_public_web_url(
                url,
                excluded_domains=excluded_domains,
            )
        except PublicWebUrlError as error:
            reject(_url_filter_reason(error.reason))
            continue
        normalized_hostname = (
            urlsplit(normalized_url).hostname or ""
        ).casefold().removeprefix("www.")
        if allowed_domains and not hostname_matches_any(
            normalized_hostname,
            allowed_domains,
        ):
            reject("outside_allowed_domains")
            continue
        if normalized_hostname in seen_domains:
            reject("duplicate_domain")
            continue
        normalized_title = title.strip()
        if not normalized_title:
            reject("empty_title")
            continue
        normalized_content = content.strip() if isinstance(content, str) else ""
        score_value = normalize_score(item.get("score"))
        if score_value is None and item.get("score") is not None:
            reject("invalid_score")
            continue
        if score_value is not None and score_value < minimum_score:
            reject("low_score")
            continue
        if (
            score_value is not None
            and score_value < WEAK_MATCH_SCORE_THRESHOLD
            and requested_scope != "unrestricted"
            and query_anchors
            and not _has_query_anchor(
                query_anchors,
                f"{normalized_title}\n{normalized_content}",
            )
        ):
            reject("weak_query_match")
            continue
        title_signature = _text_signature(normalized_title)
        if title_signature and title_signature in seen_titles:
            reject("duplicate_title")
            continue
        content_signature = _text_signature(normalized_content)
        if len(content_signature) >= 80 and content_signature in seen_contents:
            reject("duplicate_content")
            continue
        if len(results) >= max_results:
            limit_discarded_count += 1
            continue

        normalized: JsonObject = {
            "source_id": source_id_for_url(normalized_url),
            "title": normalized_title[:MAX_RESULT_TITLE_LENGTH],
            "url": normalized_url,
            "content": normalized_content[:MAX_RESULT_CONTENT_LENGTH],
        }
        if score_value is not None:
            normalized["score"] = round(score_value, 6)
        published_date = item.get("published_date")
        if isinstance(published_date, str) and published_date.strip():
            normalized["published_date"] = published_date.strip()[
                :MAX_PUBLISHED_DATE_LENGTH
            ]
        results.append(normalized)
        seen_domains.add(normalized_hostname)
        if title_signature:
            seen_titles.add(title_signature)
        if len(content_signature) >= 80:
            seen_contents.add(content_signature)

    quality_filtered_count = sum(filter_reasons.values())
    payload: JsonObject = {
        "provider": "tavily",
        "query": query,
        "result_content_type": "search_snippet",
        "page_content_read": False,
        "requested_scope": requested_scope,
        "topic": topic,
        "time_range": time_range,
        "result_limit": max_results,
        "candidate_count": len(raw_results),
        "result_count": len(results),
        "minimum_score": minimum_score,
        "quality_filtered_count": quality_filtered_count,
        "quality_filter_reasons": filter_reasons,
        "limit_discarded_count": limit_discarded_count,
        "quality_limited": (
            len(results) < max_results and quality_filtered_count > 0
        ),
        "results": results,
    }
    response_time = response.get("response_time")
    if isinstance(response_time, (int, float)) and not isinstance(
        response_time, bool
    ) and math.isfinite(float(response_time)):
        payload["response_time"] = float(response_time)
    request_id = response.get("request_id")
    if isinstance(request_id, str) and request_id.strip():
        payload["request_id"] = request_id.strip()[:MAX_PROVIDER_ID_LENGTH]
    return payload


def normalize_score(value: object) -> float | None:
    """配置和结果均只接受 0 到 1 范围内的有限数值。"""
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    score = float(value)
    if not math.isfinite(score) or not 0 <= score <= 1:
        return None
    return score


def _text_signature(value: str) -> str:
    return re.sub(r"[\W_]+", "", value.casefold(), flags=re.UNICODE)


def _query_anchors(query: str) -> tuple[str, ...]:
    anchors: list[str] = []
    seen: set[str] = set()
    for match in LATIN_QUERY_TOKEN_PATTERN.finditer(query.casefold()):
        token = match.group(0)
        if token not in ENGLISH_QUERY_STOP_WORDS and token not in seen:
            anchors.append(token)
            seen.add(token)
    for match in CJK_QUERY_RUN_PATTERN.finditer(query):
        run = match.group(0)
        for index in range(len(run) - 1):
            token = run[index : index + 2]
            if token not in CJK_QUERY_STOP_BIGRAMS and token not in seen:
                anchors.append(token)
                seen.add(token)
    return tuple(anchors)


def _has_query_anchor(anchors: Sequence[str], content: str) -> bool:
    normalized_content = content.casefold()
    return any(anchor in normalized_content for anchor in anchors)


def _url_filter_reason(reason: str) -> str:
    if reason in {"search_redirect", "excluded_domain"}:
        return reason
    if reason in {"credential_url", "non_public_host", "nonstandard_port"}:
        return "unsafe_url"
    return "invalid_url"


def merge_balanced_results(
    groups: Mapping[str, JsonObject],
    errors: Mapping[str, str],
    *,
    query: str,
    international_query: str,
    topic: str,
    time_range: str | None,
) -> JsonObject:
    """按国内、国际的固定顺序合并已校验的结果，不改写单路统计。"""
    ordered: dict[str, JsonObject] = {}
    seen: set[str] = set()
    duplicates = 0
    for scope in ("domestic", "international"):
        group = groups.get(scope)
        if group is None:
            continue
        retained: list[JsonObject] = []
        for result in group["results"]:
            source_id = result["source_id"]
            if source_id not in seen:
                retained.append(result)
                seen.add(source_id)
        removed = len(group["results"]) - len(retained)
        if removed:
            duplicates += removed
            group = {
                **group,
                "results": retained,
                "result_count": len(retained),
                "quality_filter_reasons": {
                    **group["quality_filter_reasons"],
                    "cross_scope_duplicate": removed,
                },
                "quality_filtered_count": group["quality_filtered_count"] + removed,
                "quality_limited": True,
            }
        ordered[scope] = group

    payload: JsonObject = {
        "provider": "tavily",
        "result_content_type": "search_snippet",
        "page_content_read": False,
        "requested_scope": "balanced",
        "queries": {"domestic": query, "international": international_query},
        "topic": topic,
        "time_range": time_range,
        "provider_request_count": 2,
        "result_count": sum(group["result_count"] for group in ordered.values()),
        "quality_filtered_count": sum(
            group["quality_filtered_count"] for group in ordered.values()
        ),
        "cross_scope_duplicate_count": duplicates,
        "limit_discarded_count": sum(group["limit_discarded_count"] for group in ordered.values()),
        "groups": ordered,
        "partial_failure": bool(errors),
    }
    if errors:
        payload["errors"] = dict(errors)
    return payload
