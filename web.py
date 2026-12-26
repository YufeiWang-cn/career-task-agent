"""直接从源码启动本地 Agent 工作台。"""

from _bootstrap import setup_source_path

setup_source_path()

from deepseek_agent.web_app import main

if __name__ == "__main__":
    main()
