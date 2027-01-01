"""搜索和网页提取共用 Tavily 的传输、响应上限与错误映射。"""

import json
from collections.abc import Callable, Mapping
from enum import Enum
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..i18n import tr
from .base import JsonObject, ToolExecutionError


Transport = Callable[[bytes, Mapping[str, str], float], bytes]


class Endpoint(Enum):
    SEARCH = ("https://api.tavily.com/search", 1_000_000)
    EXTRACT = ("https://api.tavily.com/extract", 2_000_000)


class TavilyClient:
    """子类组装各自的请求参数，传输层只接受固定的服务端点。"""

    def __init__(self, api_key: str, *, transport: Transport | None = None) -> None:
        self._api_key = api_key.strip()
        if not self._api_key:
            raise ValueError(tr("Tavily API Key 不能为空。"))
        self._transport = transport

    def _post(
        self, endpoint: Endpoint, payload: JsonObject, timeout_seconds: float,
    ) -> JsonObject:
        url, limit = endpoint.value
        extract = endpoint is Endpoint.EXTRACT
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "deepseek-agent/0.1",
        }
        try:
            if self._transport is None:
                request = Request(url, data=body, headers=headers, method="POST")
                with urlopen(request, timeout=timeout_seconds) as response:
                    raw = response.read(limit + 1)
            else:
                raw = self._transport(body, headers, timeout_seconds)
        except HTTPError as error:
            if error.code in {401, 403}:
                message = tr("Tavily 认证失败，请检查 TAVILY_API_KEY。")
            elif error.code == 429:
                message = tr("Tavily 请求过于频繁或额度不足，请稍后重试。")
            elif extract:
                message = tr("Tavily 网页读取服务返回 HTTP {0}。", error.code)
            else:
                message = tr("Tavily 搜索服务返回 HTTP {0}。", error.code)
            raise ToolExecutionError(message) from error
        except (TimeoutError, URLError, OSError) as error:
            raise ToolExecutionError(
                tr("无法连接 Tavily 网页读取服务或请求超时。") if extract
                else tr("无法连接 Tavily 搜索服务或请求超时。")
            ) from error

        if len(raw) > limit:
            raise ToolExecutionError(
                tr("网页读取响应过大，已拒绝处理。") if extract
                else tr("联网搜索响应过大，已拒绝处理。")
            )
        try:
            decoded = json.loads(raw.decode("utf-8"))
        except (ValueError, RecursionError) as error:
            raise ToolExecutionError(
                tr("Tavily 返回了无法解析的网页读取响应。") if extract
                else tr("Tavily 返回了无法解析的响应。")
            ) from error
        if not isinstance(decoded, dict):
            raise ToolExecutionError(
                tr("Tavily 返回的网页读取响应格式无效。") if extract
                else tr("Tavily 返回的响应格式无效。")
            )
        return decoded
