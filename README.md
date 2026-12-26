# Agent Studio · DeepSeek Agent

在本机管理会话、查看执行计划、审阅工具调用。通用模式可以分析代码和处理工作区文件，求职模式可以整理简历、核对事实来源并生成有据可查的修改报告。

[快速启动](#快速启动) · [工作台指南](docs/workbench.md) · [架构与设计](docs/architecture.md) · [配置手册](docs/usage.md) · [求职助手](docs/career.md) · [评测](evals/career/README.md)

![工作台预览，左侧为会话，中间为快捷任务，底部为输入区](docs/images/workbench.png)

## 快速启动

推荐使用 Python 3.10，最低要求也为 Python 3.10。已有环境可直接运行 `python -m pip install -e .`。首次使用 Conda 时，在项目目录执行以下命令。

```powershell
conda env create -f environment.yml
conda activate agent
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

在 `.env` 中填写 `DEEPSEEK_API_KEY`，再运行 `python web.py`。浏览器将打开本机工作台，无需安装 Node.js。可先试试这条请求。

> 只读查看这个项目，找出应用入口和测试入口，说明一次工具调用从模型请求到结果保存经过哪些模块。

模型请求会把选定的对话与工具结果发送给配置的服务商。请把 `AGENT_WORKSPACE` 指向可信目录，按需配置 [Docker 命令隔离与 Tavily 联网](docs/usage.md)。本地命令模式拥有启动进程的系统权限。

## 选择入口

| 目标 | 通用模式 | 求职模式 |
| --- | --- | --- |
| 浏览器工作台，流式对话、计划与工具审批 | `python web.py` | `python web.py --career` |
| Tk 桌面端，项目管理、补丁预览与报告审阅 | `python gui.py` | `python career_gui.py` |
| 命令行，适合脚本与快速查询 | `python main.py` | `python career.py` |

三个入口共用同一套执行逻辑。求职模式使用独立档案和工具白名单。查看[报告与证据](docs/career.md)或[窄屏预览](docs/images/narrow.png)。

## 从请求到结果

1. **规划**。模型可以给出方案，或建立执行计划。运行时记录步骤进度，区分等待用户、主动停止、达到上限和正常结束。
2. **执行**。工具按索引拼接，收到明确结束标记并校验整批调用后才交给执行器。需要许可的操作会先显示[审批窗口](docs/images/approval.png)。连续失败会触发纠错提示，同一轮内的重复拒绝和结果未知请求会被拦截。
3. **核对**。会话保存执行结果。求职报告保留事实版本，来源变更后会标记过期。导出重试先比对历史快照与当前文件，避免覆盖已有内容。

## 按需加载工具

默认向模型提供完整工具定义。将 `AGENT_TOOL_MODE=search` 写入 `.env` 并重启，可让模型通过 `tool_search` 查找当前模式允许的工具。每次最多加载 3 项，新一轮重置。这样可以缩短初始请求，但检索可能增加模型调用次数。见[设计与取舍](docs/architecture.md#工具发现与失败反馈)。

## 本地验证

```powershell
python -m pip install -e ".[dev]"
python -m ruff check src tests
python -m mypy
python -m coverage run tests/run_suite.py
python -m coverage report
```

回归测试使用脚本模型和临时工作区。需要 Docker 服务的集成用例在服务不可用时会跳过。真实模型评测是独立入口，运行前请先查看[调用预算和评测说明](evals/career/README.md)。

开发时可从[模块职责与依赖方向](docs/architecture.md)开始，历史测试记录已整理到[迭代记录](docs/history.md)。
