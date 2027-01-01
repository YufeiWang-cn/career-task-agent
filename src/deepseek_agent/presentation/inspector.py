"""开发者只读检查器。仅保留公开状态、计数和工具参数结构。"""

import json
from dataclasses import dataclass
from typing import Any

from ..i18n import tr
from ..agent import Agent


_TOKEN_SOURCES = {
    "api": "模型返回",
    "estimated": "本地估算",
    "mixed": "混合来源",
    "unknown": "用量不完整",
    "unavailable": "暂无用量数据",
}
_TOOL_STATES = {
    "succeeded": "成功",
    "failed": "失败",
    "rejected": "已拒绝",
    "result_unknown": "结果待核对",
    "skipped": "已跳过",
}
_TURN_STATES = {
    "completed": "已完成",
    "waiting_user": "等待回复",
    "cancelled": "已停止",
    "failed": "未完成",
    "step_limit_reached": "已达步数上限",
    "budget_exhausted": "已达调用上限",
}


@dataclass(frozen=True)
class _Snapshot:
    summary: str
    steps: tuple[tuple[str, str], ...]
    definitions: dict[str, str]


def _parameter_shape(schema: dict[str, Any]) -> dict[str, object]:
    """只取结构约束，避免显示扩展工具内的原文、示例或默认值。"""
    shape: dict[str, object] = {}
    kind = schema.get("type")
    if kind in ("string", "number", "integer", "boolean", "object", "array", "null"):
        shape["type"] = kind
    properties = schema.get("properties")
    if isinstance(properties, dict):
        shape["properties"] = {
            name: _parameter_shape(value)
            for name, value in properties.items() if isinstance(value, dict)
        }
        required = schema.get("required")
        if isinstance(required, list):
            shape["required"] = [name for name in properties if name in required]
    items = schema.get("items")
    if isinstance(items, dict):
        shape["items"] = _parameter_shape(items)
    for key in ("minimum", "maximum", "minLength", "maxLength", "minItems", "maxItems"):
        if isinstance(schema.get(key), (int, float)):
            shape[key] = schema[key]
    if isinstance(schema.get("additionalProperties"), bool):
        shape["additionalProperties"] = schema["additionalProperties"]
    return shape


def snapshot(agent: Agent) -> _Snapshot:
    definitions = dict.fromkeys(agent.tool_names, tr("当前没有可显示的参数定义。"))
    for schema in getattr(agent, "tool_schemas", ()):
        function = schema.get("function", {})
        name = function.get("name")
        parameters = function.get("parameters")
        if name in definitions and isinstance(parameters, dict):
            definitions[name] = json.dumps(
                {"name": name, "parameters": _parameter_shape(parameters)},
                ensure_ascii=False, indent=2,
            )

    outcome = agent.last_turn_outcome
    steps = []
    summary = [tr("当前会话尚无可显示的轮次记录。")]
    # 最近一轮属于 Agent 实例。先核对会话，再读取工具记录及与该轮对应的额度。
    owner = getattr(outcome, "session_id", None)
    if outcome is not None and owner and owner == agent.session_id:
        code = outcome.status.value
        state = tr(_TURN_STATES.get(code, "未知状态"))
        summary = [tr("当前会话上一轮    {0}（{1}）    ·    {2} 步", state, code, outcome.steps_completed)]
        budget = agent.model_budget_snapshot.get("turn")
        if isinstance(budget, dict):
            summary[0] += tr("    ·    模型调用 {0} / {1} 次", budget['used'], budget['limit'])
        for record in outcome.tool_records:
            name = record.tool_name if record.tool_name in definitions else tr("未注册工具")
            state = record.status.value
            steps.append((name, f"{tr(_TOOL_STATES[state])} · {state}"))

    metrics = getattr(agent, "runtime_metrics", None)
    if metrics is not None:
        summary.append(
            tr("本次运行累计（跨会话）    请求 {0}    调用尝试 {1}    重试 {2}    请求失败 {3}", metrics.model_requests, metrics.api_attempts, metrics.retries, metrics.failed_requests)
        )
        source = tr(_TOKEN_SOURCES.get(metrics.token_source, "暂无用量数据"))
        usage = tr("累计 Token（跨会话）    {0}", source)
        if metrics.token_source != "unavailable":
            usage += tr("    输入 {0}    输出 {1}", metrics.input_tokens, metrics.output_tokens)
        if metrics.usage_unknown_attempts:
            usage += tr("    用量未知 {0} 次", metrics.usage_unknown_attempts)
        summary.append(usage)
    return _Snapshot("\n".join(summary), tuple(steps), definitions)
