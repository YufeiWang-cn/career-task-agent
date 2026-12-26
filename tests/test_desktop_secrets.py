"""桌面密钥只以虚构文本在内存中测试，不读写真实配置。"""

import base64
import ctypes
import sys
import unittest
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent import desktop_secrets as secrets


class DesktopSecretsTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "仅在 Windows 上执行真实 DPAPI 往返")
    def test_round_trip_with_synthetic_unicode_key(self):
        key = "虚构-离线测试-α-123"
        protected = secrets.protect_key(key)
        encrypted = base64.b64decode(protected, validate=True)
        self.assertNotIn(key.encode(), encrypted)
        self.assertNotEqual(protected, key)
        self.assertEqual(secrets.unprotect_key(protected), key)

    def test_empty_invalid_and_plaintext_inputs_are_rejected(self):
        for value in ("", " ", "伪造的明文", "FAKE-INVALID!", base64.b64encode(b"fake").decode()):
            with self.subTest(value=value), self.assertRaises(secrets.SecretError) as caught:
                secrets.unprotect_key(value)
            if value.strip():
                self.assertNotIn(value, str(caught.exception))
        with self.assertRaises(secrets.SecretError):
            secrets.protect_key("   ")

    def test_non_windows_never_falls_back_to_plaintext(self):
        with patch.object(sys, "platform", "linux"):
            for operation in (secrets.protect_key, secrets.unprotect_key):
                with self.assertRaisesRegex(secrets.SecretError, "Windows"):
                    operation("FAKE_ONLY")

    def test_native_failure_is_sanitized_without_fallback(self):
        with (
            patch.object(sys, "platform", "win32"),
            patch.object(ctypes, "WinDLL", create=True, side_effect=OSError("PRIVATE_ERROR")),
        ):
            for operation in (secrets.protect_key, secrets.unprotect_key):
                with self.assertRaises(secrets.SecretError) as caught:
                    operation("PRIVATE_INPUT")
                self.assertNotIn("PRIVATE", str(caught.exception))
                self.assertTrue(caught.exception.__suppress_context__)

    def test_user_scope_no_ui_and_native_output_freed_even_if_decoding_fails(self):
        for decrypt in (False, True):
            with self.subTest(decrypt=decrypt):
                crypt, kernel = Mock(), Mock()
                allocated = (ctypes.c_ubyte * 2)(0xFF, 0xFE)

                def transform(data, description, entropy, reserved, prompt, flags, output):
                    target = ctypes.cast(output, ctypes.POINTER(secrets._DataBlob)).contents
                    target.pbData = allocated
                    target.cbData = len(allocated)
                    return True

                native = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
                native.side_effect = transform
                kernel.LocalFree.return_value = None
                with (
                    patch.object(sys, "platform", "win32"),
                    patch.object(ctypes, "WinDLL", create=True, side_effect=[crypt, kernel]),
                ):
                    if decrypt:
                        with self.assertRaises(secrets.SecretError):
                            secrets.unprotect_key("ZmFrZQ==")
                    else:
                        self.assertEqual(secrets.protect_key("fake"), "//4=")
                native.assert_called_once()
                self.assertEqual(native.call_args.args[1:6], (None, None, None, None, 1))
                self.assertEqual(len(native.argtypes), 7)
                kernel.LocalFree.assert_called_once()
                self.assertEqual(bytes(allocated), b"\0\0")
