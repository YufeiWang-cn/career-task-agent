"""为助手回复和工具详情排版 JSON，保留所有字段、数字和转义的原始写法。"""

import json
import re
from io import StringIO


_MAX_SOURCE = 128 * 1024
_MAX_PREVIEW = 512 * 1024
_MAX_DEPTH = 64
# 仅在标准库校验通过后分词。字符串内的引号、反斜杠和空白均原样保留。
_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[{}\[\],:]|[^\s{}\[\],:"]+')


def _reject_constant(value: str) -> None:
    raise ValueError(value)


def json_preview(source: str) -> str | None:
    """详情仅在有不同排版时增加预览页，超长输入无需解析。"""
    if len(source) > _MAX_SOURCE:
        return None
    result = format_json_document(source)
    return result if result != source else None


def format_json_document(source: str) -> str | None:
    """识别完整的 JSON 对象或数组。排版超限时保留原文，其他文本返回 None。"""
    if not source.lstrip().startswith(("{", "[")):
        return None
    try:
        # 只检查语法，不用解析结果生成预览，以免合并重名键或改变数字精度。
        json.loads(source, parse_int=str, parse_float=str, parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        return None

    if len(source) > _MAX_SOURCE:
        return source
    output = StringIO()
    depth = 0
    previous = ""
    for match in _TOKEN.finditer(source):
        token = match.group()
        if token in ("}", "]"):
            depth -= 1
            if previous not in ("{", "["):
                output.write("\n" + "  " * depth)
        elif previous in ("{", "[", ","):
            output.write("\n" + "  " * depth)
        elif previous == ":":
            output.write(" ")
        if token in ("{", "["):
            depth += 1
            if depth > _MAX_DEPTH:
                return source
        output.write(token)
        if output.tell() > _MAX_PREVIEW:
            return source
        previous = token
    return output.getvalue()
