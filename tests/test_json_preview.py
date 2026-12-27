"""助手回复和工具详情的 JSON 预览只调整空白，原文由调用方保留。"""

import unittest
from unittest.mock import patch

from _path_setup import add_src_to_path

add_src_to_path()

from deepseek_agent.presentation.json_preview import json_preview
from deepseek_agent.presentation.markdown import parse_markdown


class JsonPreviewTests(unittest.TestCase):
    def test_preview_keeps_duplicate_keys_literal_numbers_and_escapes(self):
        source = (
            r'{"k":2.5000,"k":-0,"big":1.234567890123456789e+400,'
            r'"text":"  a:\"\\,{}[]\r\n\u4e2d\/  ","list":[{},[],true,false,null]}'
        )
        expected = "\n".join([
            "{",
            '  "k": 2.5000,',
            '  "k": -0,',
            '  "big": 1.234567890123456789e+400,',
            r'  "text": "  a:\"\\,{}[]\r\n\u4e2d\/  ",',
            '  "list": [',
            "    {},",
            "    [],",
            "    true,",
            "    false,",
            "    null",
            "  ]",
            "}",
        ])
        self.assertEqual(json_preview(" \r\n" + source + "\t"), expected)
        self.assertIsNone(json_preview(expected))

    def test_automatic_json_card_keeps_source_before_normalizing_line_endings(self):
        source = ' \r\n[{"k":1.20,"k":-0},1e+400,"\\u4e2d"]\r\n\t'
        block, = parse_markdown(source)
        self.assertEqual((block.kind, block.language), ("code", "json"))
        self.assertIs(block.json_source, source)
        self.assertEqual(block.text, json_preview(source))
        self.assertIn('"k": 1.20,\n    "k": -0', block.text)
        self.assertIn('1e+400,\n  "\\u4e2d"', block.text)

    def test_unchanged_and_oversized_documents_keep_their_json_card(self):
        for value in ("{}", "[]", "[\n  1\n]", "[" * 65 + "0" + "]" * 65,
                      '["' + "长" * 131072 + '"]'):
            with self.subTest(length=len(value)):
                block, = parse_markdown(value)
                self.assertEqual((block.kind, block.language), ("code", "json"))
                self.assertIs(block.json_source, value)
                self.assertEqual(block.text, value)

    def test_only_complete_objects_and_arrays_get_an_automatic_card(self):
        for text in ('[1,]', '[NaN]', '42', '{}\r\n备注', '```json\r\n{}\r\n```'):
            with self.subTest(text=text):
                self.assertTrue(all(b.json_source is None for b in parse_markdown(text)))

    def test_invalid_nonstandard_or_non_container_values_use_only_source(self):
        for value in ("", "42", '"hello"', "[true,]", '{"open":', "[NaN]", "[Infinity]",
                      "[-Infinity]", '{"a":1} {"b":2}', "[1,\x00]", " \t{} trailing"):
            with self.subTest(value=value):
                self.assertIsNone(json_preview(value))

    def test_limits_apply_to_source_nesting_and_indentation_expansion(self):
        with patch("deepseek_agent.presentation.json_preview.json.loads") as parse:
            self.assertIsNone(json_preview('["' + "长" * 131072 + '"]'))
            parse.assert_not_called()
        self.assertIsNone(json_preview("[" * 65 + "0" + "]" * 65))
        self.assertIsNone(json_preview("[" * 64 + "0," * 4100 + "1" + "]" * 64))
        integer = "9" * 5000
        self.assertEqual(json_preview("[" + integer + "]"), "[\n  " + integer + "\n]")
