"""按需查询 DeepSeek 官方账户余额，不使用模型网关、代理配置或 SDK。"""

import json
import re
from contextlib import closing
from dataclasses import dataclass
from decimal import Decimal
from http.client import HTTPException, HTTPSConnection
from typing import Literal


_MAX_RESPONSE_BYTES = 64 * 1024
BalanceErrorCode = Literal[
    "invalid_key", "forbidden", "rate_limit", "timeout",
    "network", "redirect", "service", "invalid_response",
]


class BalanceError(RuntimeError):
    """界面按固定错误码翻译提示，不能传递原始响应、请求头或底层异常。"""

    def __init__(self, code: BalanceErrorCode) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class Balance:
    currency: str
    total_balance: Decimal
    granted_balance: Decimal
    topped_up_balance: Decimal


@dataclass(frozen=True, slots=True)
class AccountBalance:
    is_available: bool
    balances: tuple[Balance, ...]


def _amount(value: object) -> Decimal:
    # 官方返回十进制字符串，保留原始精度，不经浮点数转换或按币种四舍五入。
    if (
        not isinstance(value, str) or len(value) > 64
        or not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value)
    ):
        raise ValueError
    return Decimal(value)


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError
    return fields


def _parse(body: bytes) -> AccountBalance:
    if len(body) > _MAX_RESPONSE_BYTES:
        raise ValueError
    data = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_fields)
    if not isinstance(data, dict) or not isinstance(data.get("is_available"), bool):
        raise ValueError
    entries = data.get("balance_infos")
    if not isinstance(entries, list):
        raise ValueError
    balances = []
    for item in entries:
        if not isinstance(item, dict) or item.get("currency") not in ("CNY", "USD"):
            raise ValueError
        balances.append(Balance(
            currency=item["currency"],
            total_balance=_amount(item.get("total_balance")),
            granted_balance=_amount(item.get("granted_balance")),
            topped_up_balance=_amount(item.get("topped_up_balance")),
        ))
    return AccountBalance(data["is_available"], tuple(balances))


def _query(api_key: str) -> AccountBalance | BalanceErrorCode:
    if not isinstance(api_key, str) or not re.fullmatch(r"[a-zA-Z0-9._~+/-]+=*", api_key):
        return "invalid_key"
    # 直接连接官方主机，不跟随重定向。即使宿主启用 HTTP 调试，也不打印授权头。
    with closing(HTTPSConnection("api.deepseek.com", timeout=5)) as connection:
        connection.set_debuglevel(0)
        connection.request(
            "GET",
            "/user/balance",
            headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
        )
        with connection.getresponse() as response:
            if 300 <= response.status < 400:
                return "redirect"
            if response.status == 401:
                return "invalid_key"
            if response.status == 403:
                return "forbidden"
            if response.status == 429:
                return "rate_limit"
            if response.status != 200:
                return "service"
            return _parse(response.read(_MAX_RESPONSE_BYTES + 1))


def fetch_balance(api_key: str) -> AccountBalance:
    """同步查询一次余额，失败时仅暴露 BalanceError.code。"""
    result: AccountBalance | BalanceErrorCode
    try:
        result = _query(api_key)
    except TimeoutError:
        result = "timeout"
    except (OSError, HTTPException):
        result = "network"
    except (ValueError, RecursionError):
        result = "invalid_response"
    finally:
        del api_key
    if isinstance(result, AccountBalance):
        return result
    # 离开 except 再抛错，避免 __context__ 保留可能回显密钥的底层异常。
    raise BalanceError(result)
