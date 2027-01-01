"""统一测试发现和退出码，拒绝空跑。"""

import argparse
import threading
import unittest
from pathlib import Path


def run_suite(suite: unittest.TestSuite, *, stream=None) -> unittest.TestResult:
    if threading.current_thread() is not threading.main_thread():
        raise RuntimeError("请在主线程运行包含 Qt 界面的测试。")
    return unittest.TextTestRunner(verbosity=2, stream=stream).run(suite)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-directory", type=Path, default=Path(__file__).parent)
    parser.add_argument("--pattern", default="test_*.py")
    args = parser.parse_args()
    suite = unittest.defaultTestLoader.discover(
        str(args.start_directory), pattern=args.pattern
    )
    if not suite.countTestCases():
        parser.error("未发现测试，拒绝空跑通过。")
    result = run_suite(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
