"""核对模型档案的实际 JSON 字符数以及完整查询与精简上下文之间的隔离。"""

import json
import unittest
from copy import deepcopy
from unittest.mock import Mock

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.career.context import CareerContextBuilder
from deepseek_agent.career.domain import dependency_issues
from deepseek_agent.career.use_cases import CareerUseCases


def snapshot(count, *, title="项目", stale=False):
    facts = [
        dict(
            id=f"{index:032x}",
            fact_key=f"项目/{index}",
            category="project",
            statement=f"负责模块 {index} 的接口测试",
            revision=2,
        )
        for index in range(count)
    ]
    index = [dict(id=f["id"], key=f["fact_key"], revision=f["revision"]) for f in facts]
    documents, reviews = [], []
    if stale:
        expected = {f"{i:032x}": 1 for i in range(100)}
        actual = {f["id"]: f["revision"] for f in facts}
        reasons = dependency_issues(expected, actual, "tracked")
        for i in range(6):
            common = dict(
                title=title, dependency_status="tracked", stale=True, stale_reasons=reasons
            )
            draft = dict(
                id=f"{i + 300:032x}",
                kind="resume_draft",
                created_at="2026-01-01T10:00:00+08:00",
                **common,
            )
            documents.append(draft)
            reviews.append(
                dict(
                    id=f"{i + 400:032x}",
                    resume_id=draft["id"],
                    job_id=None,
                    status="accepted",
                    **common,
                )
            )
    return dict(documents=documents, reviews=reviews, facts=facts[:8], fact_index=index)


def build(data):
    use_cases = Mock(spec=CareerUseCases)
    use_cases.snapshot.return_value = data
    content = CareerContextBuilder(use_cases, "规则").build("模块")
    use_cases.snapshot.assert_called_once_with("模块", limit=8, include_quotes=False)
    return content.split("\n")[-2]


class CareerContextBudgetTests(unittest.TestCase):
    def bounded(self, data):
        body = build(data)
        self.assertLessEqual(len(body), 8000)
        return json.loads(body)

    def test_many_stale_dependencies_are_grouped_without_changing_full_query(self):
        data = snapshot(30, stale=True)
        before = deepcopy(data)
        result = self.bounded(data)
        self.assertEqual(data, before)
        self.assertEqual(result["facts"], data["facts"])
        self.assertEqual(result["total_facts"], 30)
        self.assertEqual(result["remaining_fact_keys"], data["fact_index"][8:])
        for name in ("documents", "reviews"):
            self.assertEqual(len(result[name]), 6)
            for record in result[name]:
                self.assertTrue(record["stale"])
                self.assertEqual(record["dependency_status"], "tracked")
                self.assertEqual(
                    record["stale_reason_counts"], {"fact_updated": 30, "fact_deleted": 70}
                )
                self.assertNotIn("stale_reasons", record)
        self.assertEqual(result["reviews"][0]["status"], "accepted")

    def test_full_index_counts_json_fields_and_separators(self):
        data = snapshot(200)
        body = build(data)
        result = self.bounded(data)
        self.assertGreater(len(body), 7900)
        self.assertEqual(result["total_facts"], 200)
        self.assertEqual(result["facts"], data["facts"])
        keys = result["remaining_fact_keys"]
        self.assertEqual(keys, data["fact_index"][8 : 8 + len(keys)])

    def test_long_escaped_metadata_leaves_room_for_the_top_ranked_fact(self):
        data = snapshot(200, title="标题" + "\x01" * 198, stale=True)
        data["facts"][0]["statement"] = '"\\' * 400
        result = self.bounded(data)
        self.assertEqual(result["facts"][0], data["facts"][0])
        self.assertTrue(result["remaining_fact_keys"])
        for group in ("documents", "reviews"):
            self.assertEqual(result[group][0]["id"], data[group][0]["id"])

    def test_shorter_facts_can_fill_space_after_a_large_fact_does_not_fit(self):
        data = snapshot(8)
        for fact in data["facts"][:2]:
            fact["statement"] = "正文" + "\x01" * 798
        result = self.bounded(data)
        self.assertEqual(result["facts"], [data["facts"][0], *data["facts"][2:]])
        self.assertEqual(result["remaining_fact_keys"], [data["fact_index"][1]])

    def test_small_records_keep_complete_stale_reason_and_revision(self):
        data = snapshot(1)
        record = dict(
            id="draft",
            stale=True,
            dependency_status="tracked",
            stale_reasons=dependency_issues({"abc": 1}, {"abc": 2}, "tracked"),
        )
        data["documents"].append(record)
        self.assertEqual(self.bounded(data)["documents"], [record])
