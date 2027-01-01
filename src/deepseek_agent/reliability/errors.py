"""将不同的 SDK 异常统一归类为稳定的模型错误类型。"""

from ..i18n import tr


class RetryableModelError(RuntimeError):
    """表示适配器或测试主动声明的临时模型错误。"""


class ModelCancelledError(RuntimeError):
    """模型调用、流式读取或退避等待期间收到停止请求，由运行时处理本轮中断。"""


def retry_after_seconds(error: Exception) -> float | None:
    """读取限流响应的 Retry-After 头；缺失或非法时返回 None。"""
    # 适配器可以直接声明临时错误。没有 HTTP 响应就没有等待头，无需加载 SDK。
    response = getattr(error, "response", None)
    if response is None:
        return None
    from openai import RateLimitError

    if not isinstance(error, RateLimitError):
        return None
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    raw_value = headers.get("retry-after")
    if raw_value is None:
        return None
    try:
        return max(0.0, float(raw_value))
    except (TypeError, ValueError):
        return None


class ModelCallError(RuntimeError):
    """向上层报告归类后的模型调用错误及其是否可重试。"""

    def __init__(
        self,
        message: str,
        *,
        category: str,
        retryable: bool,
        partial: bool,
    ) -> None:
        super().__init__(message)
        self.category = category
        self.retryable = retryable
        self.partial = partial


def classify_model_error(error: Exception) -> tuple[str, bool, str]:
    """返回错误类别、是否可重试和适合展示给用户的消息。"""
    if isinstance(error, RetryableModelError):
        return "temporary", True, tr("模型服务暂时不可用")
    from openai import (
        APIConnectionError, APIStatusError, APITimeoutError, AuthenticationError,
        BadRequestError, InternalServerError, RateLimitError,
    )

    if isinstance(error, APITimeoutError):
        return "timeout", True, tr("模型请求超时")
    if isinstance(error, RateLimitError):
        return "rate_limit", True, tr("模型请求受到限流")
    if isinstance(error, APIConnectionError):
        return "connection", True, tr("无法连接模型服务")
    if isinstance(error, InternalServerError):
        return "server", True, tr("模型服务器发生临时错误")
    if isinstance(error, AuthenticationError):
        return "authentication", False, tr("模型认证失败，请检查 API Key")
    if isinstance(error, BadRequestError):
        return "bad_request", False, tr("模型请求参数错误")
    if isinstance(error, APIStatusError):
        status_code = error.status_code
        retryable = status_code >= 500
        message = (
            tr("模型服务器发生临时错误")
            if retryable
            else tr("模型请求失败，HTTP 状态码 {0}", status_code)
        )
        return f"http_{status_code}", retryable, message
    return type(error).__name__, False, tr("模型调用发生未预期错误")
