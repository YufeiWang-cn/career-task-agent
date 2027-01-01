"""验证不同平台的 Qt 清单，避免把文件名误当成可分发的组件。"""

import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


path = Path(__file__).resolve().parents[1] / "packaging/notices.py"
spec = importlib.util.spec_from_file_location("packaging_notices", path)
assert spec and spec.loader
notices = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notices)


class PackagingNoticeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.stage = Path(tmp.name)
        mock = patch.object(notices.metadata, "version", return_value=notices.QT)
        mock.start()
        self.addCleanup(mock.stop)

    def stub(self, *files):
        for entry in files:
            lib = self.stage / entry
            lib.parent.mkdir(parents=True, exist_ok=True)
            lib.touch()

    def test_inventory_matches_native_file_layouts(self):
        cases = (
            "_internal/Qt6{0}.dll",
            "_runtime-x64-py310/PySide6/Qt6{0}.dll",
            "_runtime-arm64-py312/PySide6/Qt6{0}.dll",
            "_internal/PySide6/Qt/lib/libQt6{0}.so.6",
            "CareerTask.app/Contents/Frameworks/Qt{0}.framework/Versions/A/Qt{0}",
        )
        for fmt in cases:
            with self.subTest(fmt=fmt), tempfile.TemporaryDirectory() as tmp:
                self.stage = Path(tmp)
                self.stub(*(fmt.format(name) for name in ("Core", "Gui", "Widgets", "Svg")))
                text = notices._qt_notices(self.stage, check=True)
                self.assertIn("Qt6Widgets", text)
                self.assertIn("qtsvg-everywhere-src", text)
                self.stub(fmt.format("NotReviewed"))
                with self.assertRaisesRegex(ValueError, "NotReviewed"):
                    notices._qt_notices(self.stage, check=True)

    def test_linux_image_plugins_wayland_and_translations(self):
        self.stub(*(f"_internal/libQt6{lib}.so.6.10.3"
                    for lib in ("Core", "Gui", "Widgets", "XcbQpa", "WaylandClient",
                                "WlShellIntegration")))
        self.stub("_internal/plugins/libqwebp.so", "_internal/translations/qtbase_zh_CN.qm")
        text = notices._qt_notices(self.stage, check=True)
        self.assertIn("Qt6WlShellIntegration", text)
        self.assertNotIn("qtwayland-everywhere-src", text)
        for package in ("qtbase", "qtimageformats", "qttranslations"):
            self.assertIn(f"{package}-everywhere-src", text)

    def test_empty_framework_folder_is_not_a_library(self):
        self.stub("CareerTask.app/Contents/Frameworks/QtCore.framework/Resources/Info.plist")
        with self.assertRaisesRegex(ValueError, "Missing Qt6Core"):
            notices._qt_notices(self.stage, check=True)
