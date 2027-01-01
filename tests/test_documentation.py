"""保护双语文档、分语言配图、操作入口和示例的对应关系。"""

import ast
import json
import re
import unittest
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
GUIDES = (
    "docs/architecture", "docs/career", "docs/desktop-packages", "docs/developers",
    "docs/history", "docs/usage", "docs/windows", "docs/workbench", "evals/career/README",
)
DETAILS = [(f"{base}.md", f"{base}.en.md") for base in GUIDES]
PAIRS = [("README.md", "README.en.md"), ("docs/desktop-zh.md", "docs/desktop-en.md"), *DETAILS]
FENCES = re.compile(r"^```(\w*)\n(.*?)^```$", re.MULTILINE | re.DOTALL)
LINKS = re.compile(r'\]\(([^)\s]+)\)|(?:href|src)="([^"]+)"')
PICTURES = re.compile(r"!\[[^\]]*\]\(([^)]+)\)")


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def headings(body):
    return re.findall(r"^(#+) (.+)$", FENCES.sub("", body), re.MULTILINE)


def links(body):
    for markdown, html in LINKS.findall(FENCES.sub("", body)):
        yield markdown or html


def anchors(path):
    return {
        re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
        for _, title in headings(read(path))
    }


class DocumentationTests(unittest.TestCase):
    def test_paired_guides_link_back_and_keep_outline_and_examples(self):
        for zh, en in PAIRS:
            with self.subTest(page=en):
                chinese, english = read(zh), read(en)
                self.assertIn(Path(en).name, links(chinese))
                self.assertIn(Path(zh).name, links(english))
                if (zh, en) in DETAILS:
                    self.assertEqual([level for level, _ in headings(chinese)],
                                     [level for level, _ in headings(english)])
                    self.assertEqual([kind for kind, _ in FENCES.findall(chinese)],
                                     [kind for kind, _ in FENCES.findall(english)])
                    for kind, snippet in FENCES.findall(english):
                        if kind == "python":
                            ast.parse(snippet)
                        elif kind == "json":
                            json.loads(snippet)

    def test_readmes_and_guides_embed_matching_scenes_in_their_own_language(self):
        required = {
            "README.md": {"hero", "usage", "desktop-welcome", "desktop",
                          "desktop-general", "brand", "approval", "narrow"},
            "docs/windows.md": {"desktop-setup", "desktop-tools", "desktop-drafts", "desktop-about"},
            "docs/desktop-zh.md": {"desktop", "usage"},
            "docs/workbench.md": {"approval"},
        }
        for zh, en in PAIRS:
            with self.subTest(page=en):
                original = [Path(p).stem for p in PICTURES.findall(read(zh))]
                translated = [Path(p).stem for p in PICTURES.findall(read(en))]
                self.assertFalse(any(name.endswith("-en") for name in original))
                scenes = [name.removesuffix("-zh") for name in original]
                self.assertLessEqual(required.get(zh, set()), set(scenes))
                self.assertEqual(translated, [scene + "-en" for scene in scenes])

    def test_english_navigation_keeps_readers_in_english(self):
        chinese_guides = {(ROOT / zh).resolve() for zh, _ in DETAILS}
        for zh, en in PAIRS:
            with self.subTest(page=en):
                paths = {
                    ((ROOT / en).parent / unquote(urlsplit(link).path)).resolve()
                    for link in links(read(en)) if not urlsplit(link).scheme
                }
                self.assertFalse((paths & chinese_guides) - {(ROOT / zh).resolve()})
                if en == "README.en.md":
                    self.assertLessEqual({(ROOT / page).resolve() for _, page in DETAILS}, paths)

    def test_both_history_pages_keep_the_original_web_screens_discoverable(self):
        for page in ("docs/history.md", "docs/history.en.md"):
            with self.subTest(page=page):
                archived = {"images/workbench.png", "images/career.png"}
                self.assertLessEqual(archived, set(links(read(page))))

    def test_local_links_and_heading_targets_exist(self):
        pages = [name for pair in PAIRS for name in pair]
        pages.extend(["docs/desktop-platforms.md", "docs/releases/v0.4.1.md", "docs/releases/v0.4.2.md"])
        for page in pages:
            source = ROOT / page
            for url in links(read(page)):
                link = urlsplit(url)
                if link.scheme or link.netloc:
                    continue
                target = source.parent / unquote(link.path) if link.path else source
                with self.subTest(page=page, link=url):
                    self.assertTrue(target.exists(), target)
                    if link.fragment and target.suffix == ".md":
                        self.assertIn(unquote(link.fragment), anchors(target))
