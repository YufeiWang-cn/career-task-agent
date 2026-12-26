"""PyInstaller 图形入口，不依赖工作目录或外部解释器。"""

import multiprocessing

if __name__ == "__main__":
    multiprocessing.freeze_support()
    from deepseek_agent.desktop.app import main

    raise SystemExit(main())
