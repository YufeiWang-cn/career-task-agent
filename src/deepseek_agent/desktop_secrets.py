"""桌面版密钥保护。使用当前 Windows 用户的 DPAPI，不读取或写入配置。"""

import base64
import ctypes
import sys
from ctypes import wintypes

from .i18n import tr

_CRYPTPROTECT_UI_FORBIDDEN = 0x01
_LOAD_LIBRARY_SEARCH_SYSTEM32 = 0x0800


class SecretError(RuntimeError):
    """可直接展示给用户的密钥保护错误，不包含密钥和底层异常正文。"""


class _DataBlob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_ubyte))]


class _PromptStruct(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("dwPromptFlags", wintypes.DWORD),
        ("hwndApp", wintypes.HWND),
        ("szPrompt", wintypes.LPCWSTR),
    ]


def _dpapi(value: str, *, decrypt: bool) -> str:
    if sys.platform != "win32":
        raise SecretError(tr("桌面密钥保护仅支持 Windows。"))
    if not isinstance(value, str) or not value.strip():
        raise SecretError(tr("密钥或加密数据不能为空。"))

    try:
        crypt = ctypes.WinDLL("crypt32.dll", winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
        kernel = ctypes.WinDLL("kernel32.dll", winmode=_LOAD_LIBRARY_SEARCH_SYSTEM32)
        transform = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
        transform.argtypes = [
            ctypes.POINTER(_DataBlob),
            ctypes.POINTER(wintypes.LPWSTR) if decrypt else wintypes.LPCWSTR,
            ctypes.POINTER(_DataBlob),
            wintypes.LPVOID,
            ctypes.POINTER(_PromptStruct),
            wintypes.DWORD,
            ctypes.POINTER(_DataBlob),
        ]
        transform.restype = wintypes.BOOL
        free = kernel.LocalFree
        free.argtypes = [wintypes.HLOCAL]
        free.restype = wintypes.HLOCAL

        source = (
            bytearray(base64.b64decode(value, validate=True))
            if decrypt
            else bytearray(value, "utf-8")
        )
        output = _DataBlob()
        try:
            if not 0 < len(source) <= 0xFFFFFFFF:
                raise ValueError
            buffer = (ctypes.c_ubyte * len(source)).from_buffer(source)
            data = _DataBlob(len(source), buffer)
            # 不使用机器范围标志，不请求描述字符串或交互式提示。
            ok = transform(
                ctypes.byref(data),
                None,
                None,
                None,
                None,
                _CRYPTPROTECT_UI_FORBIDDEN,
                ctypes.byref(output),
            )
            if not ok or not output.pbData or not output.cbData:
                raise ValueError
            view = ctypes.cast(
                output.pbData, ctypes.POINTER(ctypes.c_ubyte * output.cbData)
            ).contents
            if decrypt:
                key = str(memoryview(view), "utf-8")
                if not key.strip():
                    raise ValueError
                return key
            return base64.b64encode(memoryview(view)).decode("ascii")
        finally:
            # 擦除可变缓冲区。Windows 分配的输出必须由 LocalFree 释放。
            source[:] = b"\0" * len(source)
            if output.pbData:
                try:
                    ctypes.memset(output.pbData, 0, output.cbData)
                finally:
                    if free(output.pbData):
                        raise OSError
    except Exception:
        message = (
            tr("无法解密密钥，请使用原 Windows 用户或重新输入密钥。")
            if decrypt
            else tr("无法保护密钥，未保存明文。")
        )
        raise SecretError(message) from None


def protect_key(key: str) -> str:
    """返回经过 Windows 当前用户保护的 Base64 文本。"""
    return _dpapi(key, decrypt=False)


def unprotect_key(value: str) -> str:
    """读取当前用户保护的密钥，拒绝无效密文。"""
    return _dpapi(value, decrypt=True)
