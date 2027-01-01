"""经典界面双语回归。仅用临时配置、离线 Agent 和隐藏窗口。"""

import ast
import json
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from string import Formatter
from tkinter import ttk
from unittest.mock import Mock, patch

from _path_setup import add_src_to_path

add_src_to_path()

from _ui_test_support import FakeUiAgent
from test_ui_cards import _HiddenViewerWindow
from deepseek_agent import gui_app
from deepseek_agent.config import Settings
from deepseek_agent.i18n import get_language, set_language, tr, using_language
from deepseek_agent.ui import tk_app
from deepseek_agent.ui.cards import MarkdownCodeCard, PlanCard, ToolCallCard
from deepseek_agent.ui.formatting import _confirmation_content_previews


class TkMessagesTests(unittest.TestCase):
    def test_registered_labels_and_prompts_have_matching_english_fields(self):
        ui = Path(tk_app.__file__).parent
        texts = {style[1] for style in PlanCard._STATUS_STYLES.values()}
        for path in [Path(gui_app.__file__), *ui.glob("*.py")]:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call) or not node.args:
                    continue
                if ast.unparse(node.func) not in ("tr", "self._labels.bind"):
                    continue
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    texts.add(arg.value)

        def fields(text):
            return sorted(key for _, key, _, _ in Formatter().parse(text) if key is not None)

        with using_language("en"):
            for text in texts:
                with self.subTest(source=text):
                    translated = tr(text)
                    self.assertTrue(translated.strip())
                    self.assertNotRegex(translated, r"[\u3400-\u9fff]")
                    self.assertEqual(fields(text), fields(translated))

    def test_restore_tool_status_across_interface_languages(self):
        for language in ("en", "zh"):
            with using_language(language):
                for output, status in (
                    ("Tool execution failed: example", "failed"),
                    ("工具执行失败：示例", "failed"),
                    ("User denied this tool call.", "rejected"),
                    ("用户拒绝执行该工具。", "rejected"),
                    ("Tool result unknown. Verify the actual state. example", "result_unknown"),
                    ("Turn stopped by user. Tool skipped.", "skipped"),
                    ("ordinary output", "succeeded"),
                ):
                    self.assertEqual(ToolCallCard._restored_status(output).value, status)

    def test_tool_labels_change_but_user_values_stay_intact(self):
        original = "发送\n{question} / 工作区"
        preview = json.dumps({"content": original})
        query = json.dumps({"question": "查找 {value}", "urls": ["https://example.invalid"]})
        with using_language("zh"):
            self.assertEqual(_confirmation_content_previews(preview)[0][1:3], ("内容预览", original))
        with using_language("en"):
            label, value = _confirmation_content_previews(preview)[0][1:3]
            self.assertEqual(label, tr("内容预览"))
            self.assertEqual(value, original)
            summary = ToolCallCard._make_argument_summary("read_web_page", query)
            self.assertIn("查找 {value}", summary)
            self.assertNotIn("核对", summary)

    def test_classic_entry_loads_preference_and_restores_callers_language(self):
        observed = []
        with tempfile.TemporaryDirectory() as folder, using_language("zh"):
            path = Path(folder)
            path.joinpath("language.txt").write_text("en", encoding="ascii")
            with (
                patch("deepseek_agent.desktop_profile.data_directory", return_value=path),
                patch.object(gui_app, "_start", lambda mode: observed.append((mode, get_language()))),
            ):
                gui_app.career_main()
            self.assertEqual(observed, [("career", "en")])
            self.assertEqual(get_language(), "zh")


class HiddenTkTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk 不可用：{error}")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.errors = []
        self.root.report_callback_exception = lambda _, e, tb: self.errors.append(e)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        profile = patch("deepseek_agent.desktop_profile.data_directory", return_value=self.folder)
        profile.start()
        self.addCleanup(profile.stop)
        self.addCleanup(set_language, get_language(), persist=False)
        set_language("zh", persist=False)
        dialog = patch("tkinter.messagebox.showerror")
        self.dialog = dialog.start()
        self.addCleanup(dialog.stop)

    def app(self, *, career=False):
        agent = FakeUiAgent()
        agent.career_enabled = career
        settings = Settings(
            api_key="test", base_url="https://example.invalid", model="fake", system_prompt="test",
            workspace_root=self.folder,
        )
        with patch.object(tk_app, "Agent", return_value=agent):
            app = tk_app.AgentApp(self.root, settings)
        self.addCleanup(app._on_close)
        self.root.update_idletasks()
        return app

    def tearDown(self):
        self.root.update_idletasks()
        self.assertFalse(self.root.winfo_ismapped())
        self.assertEqual(self.errors, [])

    def test_switch_keeps_draft_selection_filter_session_and_undo(self):
        app = self.app(career=True)
        draft = "发送 {name}\n  Plan B  \n"
        editor = app._input
        editor.insert("1.0", draft)
        editor.mark_set("insert", "1.3")
        editor.tag_add("sel", "1.0", "1.2")
        app._sidebar._filter_var.set("查找")
        session_id = app._agent.session_id
        for target in ("en", "zh"):
            app._language_button.invoke()
            self.root.update_idletasks()
            self.assertEqual(get_language(), target)
            self.assertEqual((self.folder / "language.txt").read_text(), target)
            self.assertEqual(app._send_button.cget("text"), tr("发送"))
            self.assertEqual(app._sidebar._session_menu.entrycget(0, "label"), tr("新建会话"))
            self.assertEqual(app._sidebar._filter_var.get(), "查找")
            self.assertEqual(app._agent.session_id, session_id)
            self.assertIs(app._input, editor)
            self.assertEqual(editor.get("1.0", "end-1c"), draft)
            self.assertEqual(editor.index("insert"), "1.3")
            self.assertEqual(editor.get("sel.first", "sel.last"), "发送")
        editor.edit_undo()
        self.assertEqual(editor.get("1.0", "end-1c"), "")
        self.assertEqual(app._agent.saved, 0)
        self.dialog.assert_not_called()

    def test_busy_or_failed_preference_write_keeps_previous_language(self):
        app = self.app()
        app._set_busy(True)
        app._language_button.invoke()
        app._switch_language()
        self.assertEqual(get_language(), "zh")
        self.assertFalse((self.folder / "language.txt").exists())
        app._set_busy(False)
        with patch("deepseek_agent.i18n.os.replace", side_effect=OSError("read only")):
            app._switch_language()
        self.dialog.assert_called_once()
        self.assertEqual(get_language(), "zh")
        self.assertEqual(app._send_button.cget("text"), "发送")
        self.assertEqual(list(self.folder.glob(".language-*")), [])

    def test_general_prompt_and_history_are_separate_from_translations(self):
        app = self.app()
        app._switch_language()
        welcome = app._conversation._empty_state_frame
        actions = next(widget for widget in welcome.winfo_children() if isinstance(widget, tk.Frame))
        buttons = actions.winfo_children()
        self.assertEqual(len(buttons), 3)
        for button in buttons:
            button.invoke()
            self.assertNotRegex(app._input.get("1.0", "end-1c"), r"[\u3400-\u9fff]")
        raw = [{"role": "user", "content": "发送"}, {"role": "assistant", "content": "查找"}]
        app._agent.history = Mock(return_value=raw)
        app._switch_language()
        app._switch_language()
        self.assertEqual(app._conversation._turn_navigation.questions, ["发送"])
        self.assertEqual(app._conversation._turn_navigation.answers, ["查找"])

    def test_career_templates_preserve_resume_path(self):
        app = self.app(career=True)
        app._switch_language()
        header = app._main_panel.grid_slaves(row=0)[0]
        self.root.update_idletasks()
        controls = app._language_button.master
        header.event_generate("<Configure>", width=controls.winfo_reqwidth() + 50)
        self.assertEqual(controls.grid_info()["row"], 1)
        header.event_generate("<Configure>", width=controls.winfo_reqwidth() + 400)
        self.assertEqual(controls.grid_info()["row"], 0)
        actions = header.grid_slaves(row=2)[0]
        buttons = {
            button.cget("text"): button
            for button in actions.winfo_children() if isinstance(button, ttk.Button)
        }
        for label in ("简历诊断", "岗位分析", "项目面试"):
            buttons[tr(label)].invoke()
            prompt = app._input.get("1.0", "end-1c")
            self.assertTrue(prompt)
            self.assertNotRegex(prompt, r"[\u3400-\u9fff]")
        path = "资料/{name}/项目.md"
        with patch.object(tk_app, "prepare_resume", return_value=path):
            buttons[tr("导入简历")].invoke()
        self.assertIn(path, app._input.get("1.0", "end-1c"))

    def test_fullscreen_code_view_keeps_original_source(self):
        set_language("en", persist=False)
        source = 'print("发送 {name}")\n'
        card = MarkdownCodeCard(tk.Text(self.root), source, "python")
        self.addCleanup(card.destroy)
        self.assertEqual(card._fullscreen_button.cget("text"), tr("全屏查看"))
        with (
            patch("tkinter.Toplevel", _HiddenViewerWindow),
            patch.object(tk.Misc, "clipboard_clear"),
            patch.object(tk.Misc, "clipboard_append") as copy,
        ):
            card._fullscreen_button.invoke()
            viewer = card._viewer
            self.assertFalse(viewer._window.winfo_ismapped())
            self.assertIn(tr("退出全屏  F11"), viewer._fullscreen_button.cget("text"))
            viewer._copy_current()
            copy.assert_called_once_with(source)
            viewer.close()
