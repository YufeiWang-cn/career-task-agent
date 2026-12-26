"""从任意工作目录运行本仓库。保留旧版 Python 能解析的前置检查。"""

import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent


def setup_source_path():
    if sys.version_info < (3, 10):
        raise SystemExit(
            "Python 3.10 or newer is required. Current interpreter: {} ({}).\n"
            "Activate the agent environment or use scripts/start.cmd on Windows."
            .format(sys.executable, sys.version.split()[0])
        )
    source = str(ROOT / "src")
    if source in sys.path:
        sys.path.remove(source)
    sys.path.insert(0, source)


if __name__ == "__main__":
    setup_source_path()
    try:
        from deepseek_agent.launcher import main
    except ImportError as error:
        raise SystemExit(
            'Missing dependency {} in {}.\nPowerShell: & "{}" -m pip install -e "{}"'
            .format(error.name or error, sys.executable, sys.executable, ROOT)
        ) from error
    raise SystemExit(main())
