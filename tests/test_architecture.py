"""约束模块依赖方向，检查求职上下文隔离和事务边界。"""

import ast
import tempfile
import unittest
from contextlib import contextmanager
from dataclasses import FrozenInstanceError
from pathlib import Path

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.career.service import CareerService
from deepseek_agent.career.store import CareerStore
from deepseek_agent.runtime.contracts import RunContext
from deepseek_agent.runtime import engine
from deepseek_agent.career import use_cases
from deepseek_agent.career.domain import CareerDataError
from deepseek_agent.career.use_cases import CareerUseCases


UI_MODULES = ("desktop", "web", "cli", "presentation", "PySide6", "shiboken6")


def direct_imports(source):
    """同时识别 import、from 包 import 模块和相对导入。"""
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            names = [item.name for item in node.names]
        elif isinstance(node, ast.ImportFrom):
            prefix = f"{node.module}." if node.module else ""
            names = [prefix + item.name for item in node.names]
        else:
            continue
        for name in names:
            yield node.lineno, name.removeprefix("deepseek_agent.")


class ArchitectureTests(unittest.TestCase):
    def assert_independent(self, path, forbidden):
        for line, name in direct_imports(path.read_text(encoding="utf-8")):
            self.assertFalse(name.startswith(forbidden), f"{path.name}:{line} 引入了 {name}")

    def test_runtime_has_no_business_or_ui_imports(self):
        for path in Path(engine.__file__).parent.rglob("*.py"):
            with self.subTest(path=path):
                self.assert_independent(
                    path, UI_MODULES + ("career", "bootstrap", "config", "agent", "infrastructure")
                )

    def test_execution_components_do_not_depend_on_their_orchestrators(self):
        root = Path(engine.__file__).parents[1]
        for name in ("callbacks", "model_step", "tool_batch"):
            with self.subTest(module=name):
                self.assert_independent(
                    root / "runtime" / f"{name}.py", ("engine", "runtime.engine"),
                )
        for name in ("turn", "draft_editor"):
            with self.subTest(module=name):
                forbidden = ("window", "desktop.window")
                if name == "turn":
                    forbidden += ("PySide6", "shiboken6", "widgets", "desktop.widgets")
                self.assert_independent(root / "desktop" / f"{name}.py", forbidden)

    def test_update_selection_and_download_are_independent_of_qt_and_business_logic(self):
        root = Path(engine.__file__).parents[1]
        for name in ("updates.py", "update_download.py"):
            with self.subTest(module=name):
                self.assert_independent(
                    root / name, UI_MODULES + ("career", "bootstrap", "agent", "runtime")
                )

    def test_import_scanner_recognizes_aliases_and_package_imports(self):
        source = (
            "from .. import career as impl\n"
            "from deepseek_agent import desktop\n"
            "import PySide6 as qt, deepseek_agent.web\n"
        )
        self.assertEqual(list(direct_imports(source)), [
            (1, "career"), (2, "desktop"), (3, "PySide6"), (3, "web"),
        ])

    def test_run_context_is_immutable_and_isolated(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first = CareerService(CareerStore(root / "first.sqlite3"), root, 100_000)
            second = CareerService(CareerStore(root / "second.sqlite3"), root, 100_000)
            context = RunContext("first", "session", "run", "turn", "user evidence")
            first.bind_turn(context)
            self.assertEqual(first.run_context, context)
            self.assertEqual(first.current_user, "user evidence")
            self.assertEqual(second.current_user, "")
            with self.assertRaises(FrozenInstanceError):
                context.user_message = "changed"
            first.current_user = "next evidence"
            self.assertEqual(context.user_message, "user evidence")

    def test_use_cases_do_not_import_sqlite_or_ui(self):
        for filename in ("application.py", "use_cases.py", "domain.py", "ports.py"):
            with self.subTest(filename=filename):
                self.assert_independent(
                    Path(use_cases.__file__).with_name(filename),
                    UI_MODULES + ("sqlite3", "infrastructure", "tools", "runtime", "models"),
                )

    def test_import_use_case_can_run_without_sqlite(self):
        class MemoryRepository:
            generation = 0

            def __init__(self):
                self.documents = []

            @contextmanager
            def transaction(self):
                yield self

            def find_document(self, kind, content):
                return next(
                    (
                        doc
                        for doc in self.documents
                        if doc["kind"] == kind and doc["content"] == content
                    ),
                    None,
                )

            def count(self, collection):
                self.assert_collection = collection
                return len(self.documents)

            def insert_document(self, document):
                self.documents.append(document)
                self.generation += 1

        repository = MemoryRepository()
        business = CareerUseCases(repository)
        first = business.import_document("resume", "resume", "Synthetic evidence")
        duplicate = business.import_document("resume", "renamed", "Synthetic evidence")
        self.assertEqual(first["id"], duplicate["id"])
        self.assertEqual(len(repository.documents), 1)

    def test_failed_fact_write_rolls_back_history_and_generation(self):
        with tempfile.TemporaryDirectory() as directory:
            store = CareerStore(Path(directory) / "profile.sqlite3")
            arguments = dict(
                key="project",
                category="project",
                statement="original",
                source_id="current_user",
                source_quote="original",
                current_user="original",
            )
            fact = store.save_fact(**arguments)
            generation = store.generation
            with store.connection() as db:
                db.execute(
                    "CREATE TRIGGER reject_fact BEFORE INSERT ON facts "
                    "BEGIN SELECT RAISE(ABORT, 'injected failure'); END"
                )
            with self.assertRaises(CareerDataError):
                store.save_fact(**dict(arguments, statement="corrected"))
            self.assertEqual(store.generation, generation)
            self.assertEqual(store.snapshot()["facts"][0]["revision"], 1)
            with store.connection() as db:
                count = db.execute(
                    "SELECT COUNT(*) FROM fact_history WHERE fact_id=?", (fact["id"],)
                ).fetchone()[0]
            self.assertEqual(count, 0)
