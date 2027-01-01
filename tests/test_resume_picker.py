"""使用临时目录和文件选择回调验证简历导入前的检查与副本准备。"""

import os
import stat
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.career import resume_selection as picker


class ResumePickerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.workspace = self.root / "工作区"
        self.workspace.mkdir()
        self.choose = Mock()
        self.approve = Mock(return_value=True)

    def pick(self, path):
        self.choose.return_value = str(path) if isinstance(path, Path) else path
        return picker.select_resume(self.workspace, self.choose, self.approve)

    def test_workspace_selection_is_relative_and_requires_no_copy_or_read(self):
        nested = self.workspace / "材料"
        nested.mkdir()
        file = nested / "我的简历.PDF"
        file.write_bytes(b"synthetic pdf")
        with patch.object(Path, "open", side_effect=AssertionError("unexpected read")):
            self.assertEqual(self.pick(file), "材料/我的简历.PDF")
        self.approve.assert_not_called()
        self.choose.assert_called_once_with(self.workspace)
        self.assertEqual(list(self.workspace.iterdir()), [nested])

    def test_cancel_or_refusal_does_not_read_or_copy(self):
        file = self.root / "外部.txt"
        file.write_bytes(b"private synthetic content")
        self.assertIsNone(self.pick(""))
        self.approve.assert_not_called()
        self.approve.return_value = False
        with patch.object(Path, "open", side_effect=AssertionError("read before approval")):
            self.assertIsNone(self.pick(file))
        self.approve.assert_called_once()
        self.assertIn(file.name, self.approve.call_args.args[0])
        self.assertIn(str(self.workspace), self.approve.call_args.args[0])
        self.assertEqual(list(self.workspace.iterdir()), [])

    def test_confirmed_copy_round_trips_bytes_without_original_name_or_overwrite(self):
        for suffix in (".pdf", ".DOCX", ".txt", ".md"):
            with self.subTest(suffix=suffix):
                source = self.root / ("个人姓名" + suffix)
                source.write_bytes(b"synthetic\x00content")
                existing = self.workspace / source.name
                existing.write_bytes(b"keep")
                first = self.pick(source)
                second = self.pick(source)
                self.assertIsNotNone(first)
                self.assertIsNotNone(second)
                self.assertNotEqual(first, second)
                for relative in (first, second):
                    self.assertEqual(Path(relative).name, relative)
                    self.assertNotIn("个人姓名", relative)
                    self.assertEqual(Path(relative).suffix, suffix.lower())
                    self.assertEqual(
                        (self.workspace / relative).read_bytes(), b"synthetic\x00content"
                    )
                self.assertEqual(source.read_bytes(), b"synthetic\x00content")
                self.assertEqual(existing.read_bytes(), b"keep")
        self.assertEqual(self.approve.call_count, 8)

    def test_size_limit_uses_same_decimal_bytes_as_document_reader(self):
        source = self.root / "resume.md"
        source.write_bytes(b"x" * 5_000_000)
        copy = self.pick(source)
        self.assertIsNotNone(copy)
        self.assertEqual((self.workspace / copy).stat().st_size, 5_000_000)
        source.write_bytes(b"x" * 5_000_001)
        with self.assertRaisesRegex(picker.ResumeSelectionError, "5 MB"):
            self.pick(source)
        self.approve.assert_called_once()

    def test_sensitive_internal_hidden_and_non_document_paths_are_rejected(self):
        for file in (
            self.workspace / "data" / "career" / "old.md",
            self.workspace / ".git" / "notes.md",
            self.root / ".private" / "resume.pdf",
            self.root / ".env.txt",
            self.root / "private_key.txt",
            self.root / "credentials.txt",
            self.root / "resume.exe",
        ):
            with self.subTest(file=file.name):
                file.parent.mkdir(parents=True, exist_ok=True)
                file.write_bytes(b"never copied")
                with self.assertRaises(picker.ResumeSelectionError):
                    self.pick(file)
        folder = self.root / "folder.docx"
        folder.mkdir()
        for invalid in (folder, ("a.txt", "b.txt"), self.root / "missing.pdf"):
            with self.subTest(path=invalid), self.assertRaises(picker.ResumeSelectionError):
                self.pick(invalid)
        self.approve.assert_not_called()

    def test_network_and_device_paths_are_rejected_before_source_metadata_access(self):
        with patch.object(Path, "lstat", side_effect=AssertionError("unexpected path access")):
            for path in (
                r"\\example.invalid\share\resume.txt",
                r"\\?\C:\resume.pdf",
                r"\\.\pipe\resume.txt",
                "relative.pdf",
            ):
                with self.subTest(path=path), self.assertRaises(picker.ResumeSelectionError):
                    self.pick(path)
        self.approve.assert_not_called()

    def test_mapped_drive_and_windows_hidden_or_reparse_attributes_are_rejected(self):
        source = self.root / "resume.pdf"
        source.write_bytes(b"synthetic")
        if os.name == "nt":
            kernel = Mock()
            kernel.GetDriveTypeW.side_effect = [3, 4]
            with patch.object(picker.ctypes, "WinDLL", return_value=kernel):
                with self.assertRaises(picker.ResumeSelectionError):
                    self.pick(source)
        original = Path.lstat
        for attribute in (stat.FILE_ATTRIBUTE_HIDDEN, stat.FILE_ATTRIBUTE_REPARSE_POINT):

            def metadata(path):
                if path == source:
                    return SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=attribute)
                return original(path)

            with patch.object(Path, "lstat", metadata):
                with self.assertRaises(picker.ResumeSelectionError):
                    self.pick(source)
        self.approve.assert_not_called()

    def test_source_replaced_while_waiting_does_not_get_copied(self):
        file = self.root / "cv.md"
        file.write_bytes(b"first")
        replacement = self.root / "new.md"
        replacement.write_bytes(b"other")

        def replace(*args, **kwargs):
            replacement.replace(file)
            return True

        self.approve.side_effect = replace
        with self.assertRaises(picker.ResumeSelectionError):
            self.pick(file)
        self.assertEqual(list(self.workspace.iterdir()), [])
        self.approve.assert_called_once()

    def test_unavailable_destination_cleans_new_file_and_preserves_source(self):
        file = self.root / "cv.txt"
        file.write_bytes(b"original")
        with patch.object(picker.WorkspaceGuard, "is_accessible", return_value=False):
            with self.assertRaises(picker.ResumeSelectionError):
                self.pick(file)
        self.approve.assert_called_once()
        self.assertEqual(list(self.workspace.iterdir()), [])
        self.assertEqual(file.read_bytes(), b"original")
