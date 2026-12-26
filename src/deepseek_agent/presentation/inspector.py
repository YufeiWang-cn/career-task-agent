"""开发者只读检查器。仅保留公开状态、计数和工具参数结构。"""

import json
from dataclasses import dataclass
from typing import Any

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
    definitions = dict.fromkeys(agent.tool_names, "当前没有可显示的参数定义。")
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
    summary = ["尚无已结束的对话轮次。"]
    if outcome is not None:
        summary = [f"上一轮  {outcome.status.value}    ·    {outcome.steps_completed} 步"]
        budget = agent.model_budget_snapshot.get("turn")
        if isinstance(budget, dict):
            summary[0] += f"    ·    模型调用 {budget['used']} / {budget['limit']} 次"
        for record in outcome.tool_records:
            name = record.tool_name if record.tool_name in definitions else "未注册工具"
            state = record.status.value
            steps.append((name, f"{_TOOL_STATES[state]} · {state}"))

    metrics = getattr(agent, "runtime_metrics", None)
    if metrics is not None:
        summary.append(
            f"运行累计    请求 {metrics.model_requests}    调用尝试 {metrics.api_attempts}"
            f"    重试 {metrics.retries}    请求失败 {metrics.failed_requests}"
        )
        source = _TOKEN_SOURCES.get(metrics.token_source, "暂无用量数据")
        usage = f"Token    {source}"
        if metrics.token_source != "unavailable":
            usage += f"    输入 {metrics.input_tokens}    输出 {metrics.output_tokens}"
        if metrics.usage_unknown_attempts:
            usage += f"    用量未知 {metrics.usage_unknown_attempts} 次"
        summary.append(usage)
    return _Snapshot("\n".join(summary), tuple(steps), definitions)
