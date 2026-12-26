"""模拟独立桌面版，确保 Python 请求不会把应用本身当成解释器再启动。"""

import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.evaluation.graders import CommandGrader
from deepseek_agent.evaluation.models import EvalCase, EvalCommand
from deepseek_agent.models import ToolCallRequest
from deepseek_agent.tool_execution import ToolExecutionStatus, ToolExecutor
from deepseek_agent.tools import (
    DockerCommandExecutor,
    RunCommandTool,
    ToolExecutionError,
    ToolRegistry,
)
from deepseek_agent.tools.command_policy import CommandPolicyResolver
from deepseek_agent.workspace import WorkspaceGuard


class FrozenCommandTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).parent
        self.guard = WorkspaceGuard(self.root, 1000)
        frozen = patch.object(sys, "frozen", True, create=True)
        executable = patch.object(sys, "executable", str(self.root / "独立助手.exe"))
        frozen.start()
        self.addCleanup(frozen.stop)
        executable.start()
        self.addCleanup(executable.stop)

    def test_local_python_is_rejected_before_confirmation_or_launch(self):
        confirmer = Mock()
        executor = ToolExecutor(ToolRegistry([RunCommandTool(self.guard)]), confirmer)
        with patch("subprocess.Popen", side_effect=AssertionError("启动了桌面版")) as launch:
            for arguments in (
                '{"command":["python","--version"]}',
                '{"command":["python3.exe","-m","unittest"]}',
                '{"command":["python","test_frozen_commands.py"]}',
            ):
                with self.subTest(arguments=arguments):
                    result = executor.execute(ToolCallRequest("test", "run_command", arguments))
                    self.assertEqual(result.status, ToolExecutionStatus.FAILED)
                    self.assertIn("独立版", result.model_result)
                    self.assertFalse(result.execution_started)
            self.assertEqual(launch.call_count, 0)
        confirmer.confirm.assert_not_called()

    def test_local_grader_does_not_substitute_the_desktop_executable(self):
        case = EvalCase(
            "sample", "离线测试", self.root, commands=(EvalCommand(("{python}", "-V")),)
        )
        completed = subprocess.CompletedProcess([], 0, stdout="", stderr="")
        with patch("subprocess.run", return_value=completed) as launch:
            result = CommandGrader().grade(self.root, case)
            self.assertEqual(launch.call_count, 0)
        self.assertFalse(result.passed)
        self.assertIn("独立版", result.details["commands"][0]["error"])
        self.assertNotIn(sys.executable, str(result.details))

    def test_docker_uses_container_python_and_preserves_confirmation(self):
        backend = DockerCommandExecutor()
        tool = RunCommandTool(self.guard, command_executor=backend)
        args = {"command": ["python3", "-m", "unittest"]}
        self.assertTrue(tool.requires_confirmation_for(args))
        with patch.object(
            backend, "prepare", side_effect=ToolExecutionError("离线停止")
        ) as prepare:
            with self.assertRaisesRegex(ToolExecutionError, "离线停止"):
                tool.execute(args)
        self.assertEqual(prepare.call_args.args[0], ("python", "-m", "unittest"))

    def test_git_and_source_interpreter_keep_their_existing_policies(self):
        resolver = CommandPolicyResolver()
        with patch("shutil.which", return_value="git.exe"):
            self.assertEqual(
                resolver.resolve({"command": ["git", "status"]}).argv, ("git.exe", "status")
            )
        with patch.object(sys, "frozen", False), patch.object(sys, "executable", "source-python"):
            policy = resolver.resolve({"command": ["python", "-V"]})
            self.assertEqual(policy.argv, ("source-python", "-V"))
            self.assertFalse(policy.requires_confirmation)
