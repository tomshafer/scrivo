import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

import yaml
from jinja2 import TemplateNotFound

from scrivo.build import render_feeds
from scrivo.config import read_config
from scrivo.page import Page, load_templates_from_dir


class TestJsonFeed(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.blog = self.root / "blog"
        self.blog.mkdir()
        (self.root / "rss.xml").write_text(
            "{{ posts|map(attribute='slug')|join(',') }}"
        )
        self.templates = load_templates_from_dir(str(self.root))
        example = Path(__file__).parents[1] / "example-config.yml"
        self.config = yaml.safe_load(example.read_text())
        self.config["site"].update(
            url="https://example.org/notes/", build_dir=str(self.root)
        )
        self.config["templates"]["feeds"].pop("json", None)

    def render(self, posts):
        path = self.root / "config.yml"
        path.write_text(yaml.safe_dump(self.config), encoding="utf-8")
        render_feeds(posts, self.templates, read_config(str(path)))
        return (self.blog / "feed.json").read_text(encoding="utf-8")

    def test_json_feed(self):
        self.config["site"]["data"] = {
            "title": 'Notes & "quotes"',
            "authors": [{"name": "Ada"}, {"name": "Sam"}],
            "language": "en",
        }
        post = Page(
            "---\ntitle: 'Café & tea'\ndate: 2025-01-01 01:00 PM\n"
            "modified: 2025-07-02 02:30 PM\nlanguage: fr\n"
            "authors: [{name: Lee}]\ntags: [tea, coffee]\n---\n"
            'A "quote" and **café**.\n\nAnother paragraph.',
            "blog/2025/01/café au lait.md",
        )
        excluded = Page("---\nfeed: false\n---\nPrivate", "blog/2025/01/private.md")
        feed = json.loads(self.render([post, excluded]))
        self.assertEqual(feed["version"], "https://jsonfeed.org/version/1.1")
        self.assertEqual(feed["title"], 'Notes & "quotes"')
        self.assertEqual(feed["home_page_url"], "https://example.org/notes/")
        self.assertEqual(feed["feed_url"], "https://example.org/notes/blog/feed.json")
        self.assertEqual(feed["authors"], [{"name": "Ada"}, {"name": "Sam"}])
        self.assertEqual(feed["language"], "en")
        (item,) = feed["items"]
        url = "https://example.org/notes/blog/2025/01/caf%C3%A9%20au%20lait.html"
        self.assertEqual(item["id"], url)
        self.assertEqual(item["url"], url)
        self.assertEqual(item["title"], "Café & tea")
        self.assertEqual(item["content_html"], post.html)
        self.assertEqual(item["date_published"], "2025-01-01T13:00:00-05:00")
        self.assertEqual(item["date_modified"], "2025-07-02T14:30:00-04:00")
        self.assertEqual(item["language"], "fr")
        self.assertEqual(item["authors"], [{"name": "Lee"}])
        self.assertEqual(item["tags"], ["tea", "coffee"])
        self.assertEqual((self.blog / "rss.xml").read_text(encoding="utf-8"), post.slug)

    def test_empty_feed_and_optional_metadata(self):
        self.config["site"]["url"] = "https://example.org/notes"
        feed = json.loads(self.render([]))
        self.assertEqual(feed["title"], "example.org")
        self.assertEqual(feed["feed_url"], "https://example.org/notes/blog/feed.json")
        self.assertEqual(feed["items"], [])
        post = Page("Text only", "blog/2025/01/one.md")
        (item,) = json.loads(self.render([post]))["items"]
        self.assertNotIn("date_published", item)
        self.assertNotIn("date_modified", item)
        self.assertNotIn("title", item)
        self.assertEqual(item["content_html"], "<p>Text only</p>")

    def test_yaml_titles_are_strings(self):
        self.config["site"]["data"] = {"title": 2026}
        posts = [
            Page("---\ntitle: 2026-01-01\n---\nNew year", "blog/2026/01/new.md"),
            Page("---\ntitle: 0\n---\nZero", "blog/2026/01/zero.md"),
        ]
        feed = json.loads(self.render(posts))
        self.assertEqual(feed["title"], "2026")
        self.assertEqual([i["title"] for i in feed["items"]], ["2026-01-01", "0"])

    def test_configured_template_takes_precedence(self):
        self.config["templates"]["feeds"]["json"] = "custom.json"
        with self.assertRaises(TemplateNotFound):
            self.render([])
        (self.root / "custom.json").write_text("custom:{{ posts|length }}")
        self.assertEqual(self.render([]), "custom:0")
