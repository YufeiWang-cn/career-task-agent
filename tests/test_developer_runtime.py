"""开发者模式不会修改求职能力边界，也不会把个人偏好写入历史系统消息。"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent import Agent
from deepseek_agent.desktop_profile import DesktopProfile
from deepseek_agent.developer_config import DeveloperConfig
from deepseek_agent.models import DeepSeekModel, TextDelta


class Echo:
    model_name = "offline"

    def __init__(self):
        self.payloads = []

    def stream(self, messages, tools):
        self.payloads.append((messages[0]["content"], tools))
        yield TextDelta("收到")


class DeveloperRuntimeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name)
        self.directory, self.workspace = base / "private", base / "workspace"
        self.workspace.mkdir()
        self.options = DeveloperConfig(True, "search", 5, 6, 1024, "只使用合成的时间示例")

    def settings(self, mode, enabled):
        options = self.options if enabled else DeveloperConfig()
        return DesktopProfile(self.workspace, mode, "offline", options).settings(self.directory)

    def test_instructions_are_per_request_and_removed_on_reopen(self):
        for mode in ("career", "general"):
            model = Echo()
            settings = self.settings(mode, True)
            agent = Agent(settings, model=model)
            self.assertEqual(agent.max_agent_steps, 5)
            self.assertEqual(settings.max_output_tokens, 1024)
            self.assertEqual(settings.max_model_calls_per_turn, 6)
            self.assertIn("tool_search", agent.tool_names)
            self.assertEqual("career_memory" in agent.tool_names, mode == "career")
            if mode == "career":
                self.assertNotIn("run_command", agent.tool_names)
            agent.chat("第一次")
            agent.save_session()
            self.assertIn(self.options.instructions, model.payloads[0][0])
            self.assertNotIn(self.options.instructions, str(agent.history()))
            for path in settings.storage_root.rglob("*.json"):
                self.assertNotIn(self.options.instructions, path.read_text(encoding="utf-8"))
            reopened = Agent(self.settings(mode, False), model=model)
            self.assertEqual(reopened.session_id, agent.session_id)
            self.assertNotIn("tool_search", reopened.tool_names)
            reopened.chat("第二次")
            self.assertNotIn(self.options.instructions, model.payloads[1][0])
            self.assertNotIn(self.options.instructions, repr(settings))

    def test_inspection_does_not_mutate_schemas_or_load_all_tools(self):
        model = Echo()
        agent = Agent(self.settings("general", True), model=model)
        schemas = agent.tool_schemas
        self.assertEqual(len(schemas), len(agent.tool_names))
        schemas[0]["function"]["parameters"].clear()
        self.assertTrue(agent.tool_schemas[0]["function"]["parameters"])
        agent.chat("计算")
        self.assertLess(len(model.payloads[0][1]), len(schemas))

    def test_sdk_is_not_created_until_first_query_then_reused(self):
        with patch("deepseek_agent.models.deepseek.OpenAI") as factory:
            model = DeepSeekModel(self.settings("general", True))
            factory.assert_not_called()
            factory.return_value.chat.completions.create.return_value = []
            list(model.stream([], []))
            list(model.stream([], []))
            factory.assert_called_once()
            self.assertEqual(factory.call_args.kwargs["max_retries"], 0)

    def test_public_api_is_reflectable_and_cached(self):
        package = sys.modules["deepseek_agent"]
        for name in package.__all__:
            self.assertIn(name, dir(package))
            self.assertIs(getattr(package, name), getattr(package, name))
        with self.assertRaises(AttributeError):
            getattr(package, "does_not_exist_123")
