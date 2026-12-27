"""统一源码与安装后的命令分发，延迟加载各界面依赖。"""

import argparse
import importlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional


_ROOT = Path(__file__).resolve().parents[2]


def launch_agent(arguments: List[str]) -> int:
    """供 scripts/start.cmd 直接运行，切换解释器前兼容 Python 3.6。"""
    candidates = []
    if os.environ.get("CAREER_PYTHON"):
        candidates.append(Path(os.path.abspath(os.environ["CAREER_PYTHON"])))
    prefix = Path(sys.prefix)
    if prefix.name.lower() == "agent":
        candidates.append(prefix / "python.exe")
    roots = [prefix, Path(sys.executable).parent]
    if prefix.parent.name.lower() == "envs":
        roots.append(prefix.parent.parent)
    conda = os.environ.get("CONDA_EXE") or shutil.which("conda")
    if conda:
        directory = Path(conda).parent
        roots.append(directory.parent if directory.name.lower() in ("scripts", "condabin") else directory)
    for root in roots:
        candidates.append(root / "envs" / "agent" / "python.exe")
    interpreter = next((candidate for candidate in candidates if candidate.is_file()), None)
    if interpreter is None:
        raise SystemExit("Cannot find the agent environment. Set CAREER_PYTHON to its python.exe path.")
    environment = os.environ.copy()
    environment.pop("PYTHONHOME", None)
    environment["PATH"] = os.pathsep.join([str(interpreter.parent),
                                           str(interpreter.parent / "Scripts"),
                                           str(interpreter.parent / "Library" / "bin"),
                                           environment.get("PATH", "")])
    command = [str(interpreter), str(_ROOT / "main.py")] + arguments
    if arguments[:1] == ["cli"] and "--check" not in arguments:
        # 同一控制台的 Ctrl+C 也可能中断父进程等待。由 CLI 处理退出和保存，
        # 避免 subprocess.call 在此时终止仍在等待用户恢复会话的子进程。
        with subprocess.Popen(command, cwd=str(_ROOT), env=environment) as child:
            while True:
                try:
                    return child.wait()
                except KeyboardInterrupt:
                    continue
    return subprocess.call(command, cwd=str(_ROOT), env=environment)


def _check() -> int:
    """只导入公共依赖，不打开窗口、读取用户配置或调用模型。"""
    from importlib.metadata import PackageNotFoundError, version

    versions = {}
    for module in ("openai", "dotenv", "pypdf"):
        try:
            loaded = importlib.import_module(module)
        except ImportError as error:
            raise SystemExit(
                f'Missing dependency {module} in {sys.executable}.\n'
                f'PowerShell: & "{sys.executable}" -m pip install -e "{_ROOT}"'
            ) from error
        versions[module] = getattr(loaded, "__version__", "installed")
    try:
        versions["PySide6"] = version("PySide6-Essentials")
    except PackageNotFoundError:
        versions["PySide6"] = None
    package = importlib.import_module("deepseek_agent")
    print(json.dumps(dict(python=sys.executable, source=package.__file__, dependencies=versions)))
    return 0


def _desktop() -> int:
    try:
        importlib.import_module("PySide6.QtWidgets")
        desktop = importlib.import_module("deepseek_agent.desktop.app")
    except ImportError as error:
        if not (error.name or "").startswith(("PySide6", "shiboken6")):
            raise
        install = f'-e "{_ROOT}[desktop]"' if (_ROOT / "pyproject.toml").is_file() else (
            '"deepseek-agent[desktop]"'
        )
        raise SystemExit(
            '当前解释器无法加载桌面组件 PySide6。请在 PowerShell 执行\n'
            f'& "{sys.executable}" -m pip install {install}\n'
            '也可用 cli、web 或 classic 子命令启动其他界面。'
        ) from error
    return desktop.main()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="职行助手。默认启动 Qt 桌面应用。", allow_abbrev=False,
        epilog="cli、web、classic 支持 --career。使用子命令的 --help 查看详情。",
    )
    parser.add_argument("--check", action="store_true", help="只检查解释器、源码和依赖")
    parser.add_argument(
        "command", nargs="?", choices=("cli", "web", "classic", "eval"),
        help="命令行、浏览器工作台、经典 Tk 桌面端或端到端评测",
    )
    parser.add_argument("arguments", nargs=argparse.REMAINDER, help=argparse.SUPPRESS)
    options = parser.parse_args(argv)
    args = options.arguments
    if options.check or "--check" in args:
        return _check()
    if options.command is None:
        return _desktop()
    if options.command == "web":
        from . import web_app

        web_app.main(args)
        return 0
    if options.command == "eval":
        from .evaluation.cli import run

        return run(args)
    mode = argparse.ArgumentParser(prog=f"{parser.prog} {options.command}", allow_abbrev=False)
    mode.add_argument("--career", action="store_true", help="使用求职档案")
    selected = "career" if mode.parse_args(args).career else None
    if options.command == "classic":
        from . import gui_app

        gui_app.main(mode=selected)
        return 0

    from . import cli

    return cli.main(mode=selected)


if __name__ == "__main__" and sys.argv[1:2] == ["--launch"]:
    raise SystemExit(launch_agent(sys.argv[2:]))
