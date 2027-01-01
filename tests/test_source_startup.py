"""验证统一源码入口、解释器选择和依赖诊断，不启动真实界面。"""

import ast
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

import deepseek_agent
from deepseek_agent import Settings, launcher, web_app
from deepseek_agent.career.documents import DocumentReader
from deepseek_agent.career.store import CareerDataError


ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "main.py"


class SourceStartupTests(unittest.TestCase):
    def test_model_and_tool_contracts_do_not_load_configuration_or_model_sdk(self):
        code = """
import sys
from deepseek_agent.models import ToolCallRequest
from deepseek_agent.tool_execution import ToolExecutor

for name in ("deepseek_agent.config", "dotenv", "openai"):
    assert name not in sys.modules, name
"""
        result = subprocess.run(
            [sys.executable, "-S", "-B", "-c", code], cwd=ROOT / "src", capture_output=True,
            text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_recovery_and_event_adapters_do_not_assemble_an_agent_on_import(self):
        code = """
import sys
from deepseek_agent import AgentCancelledError
from deepseek_agent.presentation import chat_runner, recovery
from deepseek_agent.web import controller

for name in ("agent", "runtime.engine", "bootstrap", "infrastructure.sqlite_career"):
    assert "deepseek_agent." + name not in sys.modules, name
from deepseek_agent import agent
from deepseek_agent.runtime import engine

assert AgentCancelledError is agent.AgentCancelledError is engine.AgentCancelledError
assert chat_runner.AgentCancelledError is recovery.AgentCancelledError is controller.AgentCancelledError
assert AgentCancelledError is recovery.AgentCancelledError
"""
        result = subprocess.run(
            [sys.executable, "-B", "-c", code], cwd=ROOT / "src", capture_output=True,
            text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def load_bootstrap(self):
        spec = importlib.util.spec_from_file_location("startup_bootstrap", ENTRY)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def check_from_elsewhere(self, command, **kwargs):
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run(
                [*command, "--check"], cwd=directory, capture_output=True, text=True,
                timeout=60, **kwargs,
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        state = json.loads(result.stdout)
        self.assertEqual(Path(state["source"]).resolve(), ROOT / "src/deepseek_agent/__init__.py")
        self.assertEqual(state["python"], sys.executable)
        self.assertIn("pypdf", state["dependencies"])
        self.assertIn("PySide6", state["dependencies"])

    def test_all_commands_find_this_checkout_from_other_working_directory(self):
        for command in (
            [], ["cli"], ["web"], ["eval"],
            ["cli", "--career"], ["web", "--career"],
        ):
            with self.subTest(command=command):
                self.check_from_elsewhere([sys.executable, "-B", str(ENTRY), *command])

    def test_source_import_works_with_site_packages_disabled(self):
        code = (
            "import runpy,importlib.util,json; "
            f"runpy.run_path({str(ENTRY)!r})['setup_source_path'](); "
            "print(json.dumps(importlib.util.find_spec('deepseek_agent').origin))"
        )
        with tempfile.TemporaryDirectory() as directory:
            result = subprocess.run([sys.executable, "-S", "-B", "-c", code], cwd=directory,
                                    capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(json.loads(result.stdout)), ROOT / "src/deepseek_agent/__init__.py")

    def test_old_python_gets_actionable_message_before_importing_application(self):
        for path in (ENTRY, Path(launcher.__file__)):
            ast.parse(path.read_text(encoding="utf-8"), feature_version=(3, 6))
        bootstrap = self.load_bootstrap()
        with patch.object(sys, "version_info", (3, 6, 3)):
            with self.assertRaises(SystemExit) as caught:
                bootstrap.setup_source_path()
        self.assertIn("3.10", str(caught.exception))
        self.assertIn("scripts/start.cmd", str(caught.exception))
        self.assertIn(sys.executable, str(caught.exception))

    def test_launcher_selects_agent_python_without_requiring_conda_run(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            interpreter = root / "envs" / "agent" / "python.exe"
            interpreter.parent.mkdir(parents=True)
            interpreter.write_bytes(b"")
            with (
                patch.object(sys, "prefix", str(root)),
                patch.dict(os.environ, {"CAREER_PYTHON": "", "PYTHONHOME": "wrong"}),
                patch.object(launcher.subprocess, "call", return_value=7) as call,
            ):
                self.assertEqual(launcher.launch_agent(["cli", "--career", "--check"]), 7)
            self.assertEqual(
                call.call_args.args[0],
                [str(interpreter), str(ENTRY), "cli", "--career", "--check"],
            )
            self.assertEqual(call.call_args.kwargs["cwd"], str(ROOT))
            env = call.call_args.kwargs["env"]
            self.assertNotIn("PYTHONHOME", env)
            self.assertEqual(env["PATH"].split(os.pathsep)[0], str(interpreter.parent))

    def test_launcher_prefers_configured_executable_and_keeps_arguments(self):
        with tempfile.TemporaryDirectory() as directory:
            python = Path(directory) / "my python.exe"
            python.write_bytes(b"")
            with (
                patch.dict(os.environ, {"CAREER_PYTHON": str(python)}),
                patch.object(launcher.subprocess, "call", return_value=0) as call,
            ):
                self.assertEqual(launcher.launch_agent(["eval", "my case.json"]), 0)
            self.assertEqual(
                call.call_args.args[0], [str(python), str(ENTRY), "eval", "my case.json"],
            )

    def test_cli_launcher_waits_for_same_child_after_interrupts_and_preserves_its_status(self):
        for args, result in ((["cli"], 0), (["cli", "--career"], 1)):
            with (
                self.subTest(args=args),
                patch.dict(os.environ, {"CAREER_PYTHON": sys.executable}),
                patch.object(launcher.subprocess, "Popen") as start,
            ):
                child = start.return_value.__enter__.return_value
                child.wait.side_effect = [KeyboardInterrupt(), KeyboardInterrupt(), result]
                try:
                    self.assertEqual(launcher.launch_agent(args), result)
                except KeyboardInterrupt:
                    self.fail("父进程不应提前中断 CLI 的保存流程")
                start.assert_called_once()
                self.assertEqual(start.call_args.args[0], [sys.executable, str(ENTRY), *args])
                self.assertEqual(child.wait.call_count, 3)
                child.kill.assert_not_called()
                child.terminate.assert_not_called()

    @unittest.skipUnless(sys.platform == "win32", "仅验证 Windows 启动器")
    def test_start_cmd_from_another_directory(self):
        self.check_from_elsewhere(
            [str(ROOT / "scripts/start.cmd"), "cli", "--career"],
            env=dict(os.environ, CAREER_PYTHON=sys.executable, PYTHONDONTWRITEBYTECODE="1"),
            creationflags=subprocess.CREATE_NO_WINDOW,
        )

    def test_default_routes_to_native_desktop_without_starting_real_window(self):
        app = Mock()
        app.main.return_value = 4
        with patch.dict(sys.modules, {"deepseek_agent.desktop.app": app, "PySide6.QtWidgets": Mock()}):
            self.assertEqual(launcher.main([]), 4)
        app.main.assert_called_once_with()

    def test_missing_desktop_extra_names_the_running_interpreter(self):
        with patch.dict(sys.modules, {"PySide6.QtWidgets": None}):
            with self.assertRaises(SystemExit) as caught:
                launcher.main([])
        self.assertIn("[desktop]", str(caught.exception))
        self.assertIn(sys.executable, str(caught.exception))
        self.assertIn("-m pip install", str(caught.exception))

    def test_cli_dispatches_optional_mode_and_rejects_unknown_flags(self):
        with patch.object(deepseek_agent, "cli", create=True) as entry:
            entry.main.return_value = 0
            self.assertEqual(launcher.main(["cli"]), 0)
            entry.main.assert_called_once_with(mode=None)
            entry.main.reset_mock()
            self.assertEqual(launcher.main(["cli", "--career"]), 0)
            entry.main.assert_called_once_with(mode="career")
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                launcher.main(["cli", "--unknown"])
            entry.main.assert_called_once_with(mode="career")

    def test_help_lists_only_supported_source_commands(self):
        output = io.StringIO()
        with redirect_stdout(output), self.assertRaises(SystemExit) as caught:
            launcher.main(["--help"])
        self.assertEqual(caught.exception.code, 0)
        self.assertIn("{cli,web,eval}", output.getvalue())

    def test_cli_preserves_unsaved_exit_status_in_both_modes(self):
        with patch.object(deepseek_agent, "cli", create=True) as entry:
            entry.main.return_value = 1
            self.assertEqual(launcher.main(["cli"]), 1)
            self.assertEqual(launcher.main(["cli", "--career"]), 1)

    def test_web_preserves_browser_options_and_career_mode(self):
        settings = Settings(
            api_key="offline", model="offline", base_url="https://invalid.example",
            system_prompt="synthetic",
        )
        with (
            patch.object(web_app.Settings, "from_env", return_value=settings),
            patch.object(web_app, "build_file_logger"),
            patch.object(web_app, "run_web") as run,
        ):
            self.assertEqual(launcher.main(["web", "--career", "--port", "9876", "--no-browser"]), 0)
        self.assertEqual(run.call_args.args[0].agent_mode, "career")
        self.assertEqual(run.call_args.kwargs, {"port": 9876, "open_browser": False})

    def test_eval_passes_arguments_and_exit_status_through(self):
        args = ["my case.json", "--repeat", "3"]
        with patch("deepseek_agent.evaluation.cli.run", return_value=2) as run:
            self.assertEqual(launcher.main(["eval", *args]), 2)
        run.assert_called_once_with(args)

    def test_health_check_names_the_actual_interpreter_for_missing_dependency(self):
        with patch.object(launcher.importlib, "import_module", side_effect=ImportError("missing")):
            with self.assertRaises(SystemExit) as caught:
                launcher.main(["cli", "--career", "--check"])
        self.assertIn(sys.executable, str(caught.exception))
        self.assertIn("-m pip install -e", str(caught.exception))

    def test_pdf_import_error_identifies_current_environment(self):
        with patch.dict(sys.modules, {"pypdf": None}):
            with self.assertRaises(CareerDataError) as caught:
                DocumentReader._pdf(b"pdf")
        self.assertIn(sys.executable, str(caught.exception))
        self.assertIn("pypdf", str(caught.exception))
        self.assertIn("-m pip install -e", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
