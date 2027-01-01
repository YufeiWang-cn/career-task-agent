"""本地 Web 工作台入口，复用 CLI 和 Tk 的 Agent 装配。"""

import argparse
import webbrowser
from dataclasses import replace
from logging import Logger

from .agent import Agent
from .config import PROJECT_ROOT, Settings
from .i18n import get_language, load_language, set_language, tr
from .observability import build_file_logger
from .web.controller import ApprovalGate, Workbench
from .web.server import LocalServer


def run_web(settings: Settings, logger: Logger | None = None, *,
            port: int = 0, open_browser: bool = True) -> None:
    # 语言偏好与 Qt、Tk 共用。待全部 HTTP 工作线程结束，再还原调用方的语言。
    previous = get_language()
    try:
        load_language()
        gate = ApprovalGate()
        agent = Agent(settings, confirmer=gate, logger=logger)
        with LocalServer(Workbench(agent, gate), port) as server:
            print(tr("工作台运行于 {0}，按 Ctrl+C 退出。", server.origin))
            if not open_browser or not webbrowser.open(server.launch_url):
                print(tr("本机专用链接（包含临时凭据，请勿分享）"), server.launch_url, flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                gate.cancel()
    finally:
        set_language(previous, persist=False)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="在本机启动 Agent 工作台")
    parser.add_argument("--career", action="store_true", help="使用求职档案")
    parser.add_argument("--no-browser", action="store_true", help="仅显示本机链接")
    parser.add_argument("--port", type=int, default=0, help="回环端口，默认自动选择")
    options = parser.parse_args(argv)
    if not 0 <= options.port <= 65535:
        parser.error("端口必须在 0 到 65535 之间")
    try:
        settings = Settings.from_env()
        if options.career:
            settings = replace(settings, agent_mode="career")
        logger = build_file_logger(PROJECT_ROOT / "logs" / "agent.log", settings.log_level)
        run_web(settings, logger, port=options.port, open_browser=not options.no_browser)
    except (RuntimeError, ValueError, OSError) as exc:
        parser.error(str(exc))
