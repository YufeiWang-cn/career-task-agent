"""核对主线程运行约束、失败退出码和非空测试发现。"""

import gc
import io
import subprocess
import sys
import tempfile
import textwrap
import threading
import unittest
from pathlib import Path

from run_suite import run_suite

RUNNER = Path(__file__).with_name("run_suite.py")


class SuiteRunnerTests(unittest.TestCase):
    def test_failure_is_preserved_without_changing_gc(self):
        before = gc.isenabled()

        def failure():
            self.assertEqual(gc.isenabled(), before)
            raise AssertionError("intentional failure")

        result = run_suite(
            unittest.TestSuite([unittest.FunctionTestCase(failure)]),
            stream=io.StringIO(),
        )
        self.assertFalse(result.wasSuccessful())
        self.assertEqual(len(result.failures), 1)
        self.assertEqual(gc.isenabled(), before)

    def test_background_runner_is_rejected(self):
        errors = []

        def worker():
            try:
                run_suite(unittest.TestSuite(), stream=io.StringIO())
            except RuntimeError as exc:
                errors.append(str(exc))

        thread = threading.Thread(target=worker)
        thread.start()
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(errors), 1)

    def run_child(self, code):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "case_probe.py").write_text(
                textwrap.dedent(code), encoding="utf-8"
            )
            return subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(RUNNER),
                    "--start-directory",
                    folder,
                    "--pattern",
                    "case_*.py",
                ],
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=30,
            )

    def test_process_reports_failure_and_empty_discovery(self):
        result = self.run_child("""
            import unittest
            class Probe(unittest.TestCase):
                def test_failure(self):
                    self.fail('expected failure')
        """)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("FAILED (failures=1)", result.stderr)
        empty = self.run_child("import unittest")
        self.assertEqual(empty.returncode, 2, empty.stderr)
