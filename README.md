![职行助手 CareerTask Agent，求职建议有据可查，日常任务分步完成](docs/images/brand.svg)

<p align="center">
  <a href="#快速启动"><strong>快速启动</strong></a>　·　
  <a href="docs/career.md">求职指南</a>　·　
  <a href="docs/workbench.md">通用工作台</a>　·　
  <a href="docs/architecture.md">技术架构</a>　·　
  <a href="evals/career/README.md">评测方法</a>
</p>

**职行助手是一款在本机运行、由 DeepSeek 驱动的双模式 AI 助手。** 求职时，用一段真实经历生成有出处的简历建议。处理日常项目时，让它查阅文件、拆解任务，在你确认后执行修改。

| 求职模式 · Career | 通用模式 · Task |
| :--- | :--- |
| [![求职工作台，提供诊断简历、梳理经历和匹配岗位](docs/images/career.png)](docs/career.md) | [![通用工作台，提供了解项目、审查代码和制定计划](docs/images/workbench.png)](docs/workbench.md) |
| 从 PDF、DOCX、文本简历或一段经历开始，匹配目标岗位、模拟面试，审阅并导出 Markdown 报告。 | 从指定文件夹开始，梳理代码结构、搜索和修改文件、审阅补丁。可选联网检索和 Docker 命令隔离。 |
| **试试问**　“我做过选课系统。请先追问我的职责和技术细节，再对照后端实习岗位给出修改建议。” | **试试问**　“只读查看这个项目，列出程序入口和主要依赖。先给我修改计划，等我确认。” |

## 快速启动

推荐使用 Python 3.10，最低要求也为 Python 3.10。以下命令使用 PowerShell，其他环境见[安装与配置](docs/usage.md)。

```powershell
python -m pip install -e .
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

在 `.env` 填写自己的 `DEEPSEEK_API_KEY`。建议用 `AGENT_WORKSPACE` 指定专用工作目录。运行下表任一命令即可启动，浏览器工作台无需 Node.js。

| 使用方式 | 求职模式 | 通用模式 |
| --- | --- | --- |
| 浏览器 · 流式对话、执行计划、工具审批 | `python web.py --career` | `python web.py` |
| 桌面端 · 文件选择、报告审阅、补丁预览 | `python career_gui.py` | `python gui.py` |
| 命令行 · 导入资料、查询记录 | `python career.py` | `python main.py` |

> [!IMPORTANT]
> 会话和求职档案保存在本机。调用模型时，相关对话、材料和工具结果会发送给配置的模型服务商，可能产生费用。联网搜索需另行配置。请勿分享密钥、本机启动链接或个人档案。

## 一份简历建议，如何追溯到原始经历

以仓库内的[虚构学生简历](examples/career/student_resume.md)和[实习岗位](examples/career/agent_backend_internship.md)为例。在求职命令行中依次输入以下内容。

```text
/resume examples/career/student_resume.md
/jd examples/career/agent_backend_internship.md
/match
```

1. **确认事实**　核对你的具体职责和来源原话。岗位要求不会被写成个人经历。
2. **审阅建议**　涉及个人经历的分析和修改要引用已确认的事实。一般性建议独立展示，证据不足时可以继续追问。
3. **纠正与导出**　修改事实后，依赖旧版本的报告会标记过期。重新生成并审阅后再导出。重复导出会核对已有文件，避免覆盖你的修改。

求职模式只开放与档案、报告、计划等任务相关的工具。它不会自动投递简历。完整示例见[求职模式指南](docs/career.md)。

## 通用任务如何保持可控

写入文件前，你可以核对工具、路径和参数。**拒绝本次**会跳过当前操作，**停止本轮**还会中止后续步骤，已经完成的操作保留记录。使用本地命令时，进程拥有当前系统用户的权限，请只在可信目录中启用。

<details>
<summary>查看实际审批窗口与窄屏布局</summary>

![工具审批示例，使用临时工作区和模拟数据](docs/images/approval.png)

[查看窄屏工作台](docs/images/narrow.png) · [了解工作区与命令权限](docs/usage.md)

</details>

## 给开发者

Web、Tk 和 CLI 共享同一个运行时。入口负责展示和交互，运行时协调模型、计划与工具，求职业务层管理证据依赖和存储。具体模块见[架构与设计取舍](docs/architecture.md)。

| 设计 | 实现与边界 |
| --- | --- |
| [按需加载工具](src/deepseek_agent/tools/discovery.py) | 可选 `AGENT_TOOL_MODE=search`。关闭联网的通用模式下，首轮工具定义从 10 项减到 6 项，紧凑 UTF-8 JSON 从 6,291 字节降到 3,450 字节。检索可能增加模型往返，默认仍提供完整定义。 |
| [工具反馈](src/deepseek_agent/runtime/tool_feedback.py) | 按工具名和规范化参数识别重复调用。连续失败两次后拦截原样重试。已拒绝或结果未知的相同操作，本轮不再执行。 |
| [流式工作台](src/deepseek_agent/web/controller.py) | NDJSON 分开展示文本、工具、计划和终态。首屏读取最近 60 条消息，按需向前翻页。停止请求与当轮任务绑定。 |
| [长期档案](src/deepseek_agent/career/context.py) | 用 SQLite 保存事实版本和材料依赖。自动附带的档案 JSON 上限为 8,000 字符，保留相关事实，完整来源可另行查询。 |
| [离线评测](evals/career/README.md) | 14 个合成案例、30 轮交互，逐轮核对业务状态、工具轨迹和导出结果。真实模型质量需另外评测。 |

<details>
<summary>运行代码检查与离线用例</summary>

```powershell
python -m pip install -e ".[dev]"
python -m ruff check src tests
python -m mypy
python -m coverage run tests/run_suite.py
python -m coverage report
python -m deepseek_agent.evaluation.career_cli --compare-controls --repeat 2
```

离线用例使用脚本模型和临时工作区。需要 Docker 的集成用例在服务不可用时跳过。使用付费模型前，请先查看[评测预算与对照方式](evals/career/README.md)。

</details>

[配置手册](docs/usage.md) · [模块与设计参考](docs/architecture.md) · [迭代记录](docs/history.md) · [反馈问题](https://github.com/YufeiWang-cn/career-task-agent/issues)
