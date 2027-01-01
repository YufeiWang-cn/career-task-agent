"""不依赖搜索客户端验证来源范围及合并统计。"""

import unittest
from copy import deepcopy

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.tools.web_search_results import merge_balanced_results, normalize_search_results


class SearchResultTests(unittest.TestCase):
    def normalize(self, scope, rows):
        return normalize_search_results(
            {"results": rows},
            requested_scope=scope,
            query="招聘" if scope == "domestic" else "careers",
            topic="general",
            time_range=None,
            max_results=1,
            minimum_score=0.25,
            allowed_domains=("example.org",),
            excluded_domains=("blocked.example.org",),
        )

    def test_domain_rules_apply_before_the_result_limit(self):
        group = self.normalize("domestic", [
            {"title": "相似域名", "url": "https://notexample.org"},
            {"title": "排除子域", "url": "https://jobs.blocked.example.org"},
            {"title": "保留", "url": "https://careers.example.org"},
            {"title": "超出条数", "url": "https://other.example.org"},
        ])
        self.assertEqual([row["title"] for row in group["results"]], ["保留"])
        self.assertEqual(group["quality_filter_reasons"], {
            "outside_allowed_domains": 1, "excluded_domain": 1,
        })
        self.assertEqual(group["limit_discarded_count"], 1)

    def test_merge_uses_scope_order_and_preserves_original_statistics(self):
        shared = {"title": "职位", "url": "https://example.org/jobs"}
        groups = {
            "international": self.normalize("international", [
                {"title": "低相关", "url": "https://low.example.org", "score": 0.1},
                {**shared, "url": shared["url"] + "#top"},
                {"title": "其他职位", "url": "https://other.example.org"},
            ]),
            "domestic": self.normalize("domestic", [shared]),
        }
        before = deepcopy(groups)
        merged = merge_balanced_results(
            groups, {}, query="招聘", international_query="careers", topic="general", time_range=None
        )
        self.assertEqual(groups, before)
        self.assertEqual(list(merged["groups"]), ["domestic", "international"])
        self.assertEqual(merged["result_count"], 1)
        self.assertEqual(merged["cross_scope_duplicate_count"], 1)
        self.assertEqual(merged["quality_filtered_count"], 2)
        self.assertEqual(merged["limit_discarded_count"], 1)
        international = merged["groups"]["international"]
        self.assertEqual(international["results"], [])
        self.assertTrue(international["quality_limited"])
        self.assertEqual(international["quality_filter_reasons"], {
            "low_score": 1, "cross_scope_duplicate": 1,
        })
