"""工具检索只能逐步公开当前模式的工具，权限与预算仍由原执行器负责。"""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.agent import Agent
from deepseek_agent.config import Settings
from deepseek_agent.memory import JsonProjectStore, JsonSessionStore
from deepseek_agent.models import ToolCallRequest, TextDelta
from deepseek_agent.tools import ToolExecutionError, ToolNotFoundError, build_default_registry
from test_runtime_regressions import ScriptedModel


class SearchModel(ScriptedModel):
    def __init__(self, responses):
        super().__init__(responses)
        self.schemas = []

    def stream(self, messages, tools):
        self.schemas.append({t["function"]["name"] for t in tools})
        yield from super().stream(messages, tools)


def discover(query):
    return ToolCallRequest("find", "tool_search", json.dumps({"query": query}))


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.confirmer = Mock()
        self.confirmer.confirm.return_value = False

    def agent(self, responses, **kwargs):
        self.model = SearchModel(responses)
        return Agent(
            Settings("test", "https://example.invalid", "test", "system", tool_mode="search",
                     workspace_root=self.root, **kwargs),
            model=self.model, confirmer=self.confirmer,
            session_store=JsonSessionStore(self.root / "sessions"),
            project_store=JsonProjectStore(self.root / "projects.json"),
        )

    def test_exact_lookup_adds_only_requested_schema_and_preserves_approval(self):
        write = ToolCallRequest("write", "write_text_file", '{"path":"x.txt","content":"x"}')
        agent = self.agent([
            [discover("WRITE_TEXT_FILE")], [write], [TextDelta("未写入")], [TextDelta("新轮次")],
        ])
        result = agent.chat("写文件")
        self.assertEqual([r.status.value for r in result.tool_records], ["succeeded", "rejected"])
        self.assertEqual(self.confirmer.confirm.call_count, 1)
        self.assertFalse((self.root / "x.txt").exists())
        agent.chat("重新开始")
        first, second, third, fourth = self.model.schemas
        self.assertIn("tool_search", first)
        self.assertNotIn(write.name, first)
        self.assertEqual(second, first | {write.name})
        self.assertEqual(third, second)
        self.assertEqual(fourth, first)

    def test_career_search_cannot_grant_file_or_unconfigured_network_tools(self):
        agent = self.agent([[discover("导出报告")], [TextDelta("完成")]], agent_mode="career")
        outcome = agent.chat("报告")
        self.assertIn("export_career_review", self.model.schemas[1])
        self.assertIn("career_memory", self.model.schemas[0])
        self.assertIn("export_career_review", json.loads(outcome.tool_records[0].model_result)["matches"])
        search = agent._tools.get("tool_search")
        for missing in ("write_text_file", "web_search", "run_command"):
            self.assertNotIn(missing, search.description)
            self.assertNotIn(missing, json.loads(search.execute({"query": missing}))["matches"])
            with self.assertRaises(ToolNotFoundError):
                agent._tools.prepare(missing, "{}")

    def test_not_loaded_calls_never_reach_approval_or_execution(self):
        write = ToolCallRequest("write", "write_text_file", '{"path":"x.txt","content":"x"}')
        outcome = self.agent([[write], [TextDelta("未执行")]]).chat("写入")
        self.assertFalse(outcome.tool_records[0].execution_started)
        self.assertIn("tool_search", outcome.tool_records[0].model_result)
        self.confirmer.confirm.assert_not_called()

    def test_bad_queries_and_no_match_do_not_expose_extra_schemas(self):
        registry = build_default_registry(self.root)
        registry.enable_search({"calculator"})
        search = registry.get("tool_search")
        for arguments in [{}, {"query": None}, {"query": " "}, {"query": "a" * 121},
                          {"query": "read", "limit": 999}]:
            with self.subTest(arguments=arguments), self.assertRaises(ToolExecutionError):
                search.execute(arguments)
        self.assertEqual(json.loads(search.execute({"query": "zzzzzz"})), {"matches": []})
        self.assertEqual(len(registry.schemas), 2)
        results = json.loads(search.execute({"query": "text file"}))["matches"]
        self.assertIn("read_text_file", results)
        self.assertLessEqual(len(results), 3)
        self.assertEqual(len(registry.schemas), 2 + len(results))

    def test_search_does_not_bypass_step_or_finalization_limits(self):
        agent = self.agent([[discover("apply_patch")], [TextDelta("结束")]], max_agent_steps=1)
        agent.chat("开始")
        self.assertEqual(self.model.schemas[-1], {"update_plan"})
        self.assertEqual(len(self.model.requests), 2)

    def test_chinese_intents_rank_the_expected_tool_first(self):
        registry = build_default_registry(self.root)
        registry.enable_search({"calculator", "list_directory", "read_text_file"})
        search = registry.get("tool_search")
        for query, expected in [
            ("写文件", "write_text_file"), ("写入文件", "write_text_file"),
            ("搜索文件", "search_text"), ("运行测试", "run_command"),
            ("应用补丁", "apply_patch"), ("替换文本", "replace_text"),
        ]:
            with self.subTest(query=query):
                matches = json.loads(search.execute({"query": query}))["matches"]
                self.assertEqual(matches[0], expected)

    def test_env_explicit_opt_in_and_default(self):
        with patch.dict(os.environ, {"DEEPSEEK_API_KEY": "test"}, clear=True), \
                patch("deepseek_agent.config.load_dotenv"):
            self.assertEqual(Settings.from_env().tool_mode, "all")
            os.environ["AGENT_TOOL_MODE"] = " Search "
            self.assertEqual(Settings.from_env().tool_mode, "search")
            os.environ["AGENT_TOOL_MODE"] = "unknown"
            with self.assertRaisesRegex(ValueError, "AGENT_TOOL_MODE"):
                Settings.from_env()
