import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scrivo.build import compile_site, fetch_pages, prepare_pages, render_site
from scrivo.config import read_config
from scrivo.page import Page, _footnotes


class TestBuild(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.source = root / "source"
        self.output = root / "output"
        self.output.mkdir()
        cfg = read_config(str(Path(__file__).parents[1] / "example-config.yml"))
        feeds = cfg.templates.feeds._replace(
            tags={"rss-a.xml": "alpha", "rss-c.xml": "gamma"}
        )
        self.config = cfg._replace(
            site=cfg.site._replace(
                source_dir=str(self.source), build_dir=str(self.output)
            ),
            templates=cfg.templates._replace(source_dir=str(root), feeds=feeds),
            build_count_file=None,
        )
        for name in (
            "main",
            "blog",
            "blog-index",
            "blog-archives",
            "blog-tags",
            "custom",
        ):
            (root / f"{name}.html").write_text(name + ":{{ title }}")
        for name in ("rss.xml", "feed.json"):
            (root / name).write_text("{{ posts|map(attribute='slug')|join(',') }}")

    def write(self, path, meta):
        file = self.source / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"---\n{meta}\n---\n")

    def test_classification(self):
        self.assertTrue(Page("", "blog/2025/01/post.md").is_blog)
        for path in (
            "blog/index.md",
            "blog/2025/index.md",
            "blog/2025/01/index.html",
            "blog/tags/index.md",
            "blog/archive/index.md",
            "work/index.md",
        ):
            self.assertFalse(Page("", path).is_blog)

    def test_indexes(self):
        for slug in ("blog", "blog/archive", "blog/tags"):
            self.write(f"{slug}/index.md", f"title: {slug}\ndescription: {slug}")
        self.write(
            "blog/2025/01/one.md",
            "title: A & B\ndate: 2025-01-01 01:00 PM\ntags: [alpha, beta]",
        )
        self.write(
            "blog/2025/02/two.md",
            "title: B\ndate: 2025-02-01 01:00 PM\ntags: beta\nfeed: false",
        )
        pages, posts = prepare_pages(self.config)
        by_slug = {page.slug: page for page in pages}
        self.assertEqual(len(by_slug), len(pages))
        self.assertEqual(by_slug["blog/index"].meta["posts"], posts)
        self.assertEqual(
            by_slug["blog/archive/index"].meta["description"], "blog/archive"
        )
        self.assertEqual(by_slug["blog/tags/index"].meta["tagged_posts"]["beta"], posts)
        self.assertEqual(by_slug["blog/2025/01/index"].meta["posts"], posts[1:])
        self.assertEqual(
            by_slug["blog/tags/alpha/index"].meta["tagged_posts"], {"alpha": posts[1:]}
        )
        self.assertEqual([p.meta["title"] for p in posts], ["B", "A & B"])
        self.assertEqual(posts[1].meta["tags"], ["alpha", "beta"])
        self.assertFalse(set(posts[0].related_pages.values()) - set(posts))

        render_site(self.config, pages, posts)
        blog = self.output / "blog"
        self.assertEqual((blog / "index.html").read_text(), "blog-index:blog")
        self.assertEqual((blog / "2025/01/one.html").read_text(), "blog:A &amp; B")
        for feed in ("feed.json", "rss.xml", "rss-a.xml"):
            self.assertEqual((blog / feed).read_text(), "blog/2025/01/one")
        self.assertEqual((blog / "rss-c.xml").read_text(), "")

    def test_archive_collision(self):
        self.write("blog/2025/index.md", "title: archive")
        self.write("blog/2025/01/one.md", "title: one\ndate: 2025-01-01 01:00 PM")
        pages, posts = prepare_pages(self.config)
        with self.assertRaisesRegex(ValueError, "blog/2025/index.html"):
            render_site(self.config, pages, posts)

    def test_drafts(self):
        self.write("blog/2025/01/stub.md", "draft: true")
        self.write(
            "blog/2025/01/draft.md",
            "draft: true\ntitle: draft\ndate: 2025-01-01 01:00 PM",
        )
        self.assertEqual(prepare_pages(self.config)[1], [])
        self.assertEqual(len(fetch_pages(str(self.source), include_drafts=True)), 2)
        pages, posts = prepare_pages(self.config, include_drafts=True)
        self.assertEqual([p.slug for p in posts], ["blog/2025/01/draft"])
        self.assertNotIn("blog/2025/01/stub", [p.slug for p in pages])

    def test_parallel_pages(self):
        self.write("blog/index.md", "title: Index")
        self.write("draft.md", "draft: true")
        (self.source / "empty.md").touch()
        for i in range(6):
            (self.source / f"{i}.md").write_text(
                f"---\ntitle: Post {i}\n---\nText[^a]\n\n[^a]: Note {i}"
            )

        root = str(self.source)
        # Start both builds with the same footnote counter.
        with patch.object(_footnotes, "unique_prefix", 10):
            serial = fetch_pages(root)
        with patch.object(_footnotes, "unique_prefix", 10):
            parallel = fetch_pages(root, jobs=2)

        self.assertEqual(len(parallel), 8)
        self.assertEqual(len(fetch_pages(root, include_drafts=True, jobs=2)), 9)
        self.assertEqual([vars(p) for p in parallel], [vars(p) for p in serial])
        html = "".join(p.html for p in parallel)
        self.assertEqual(len(set(re.findall(r'id="fn:([0-9]+)-a"', html))), 6)

    def test_parallel_parse_error(self):
        self.write("one.md", "title: One")
        (self.source / "bad.md").write_text("---\ntitle: Missing delimiter")
        with self.assertRaisesRegex(ValueError, "end of the YAML header"):
            compile_site(str(self.source), str(self.output), self.config, jobs=2)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_invalid_jobs(self):
        with self.assertRaisesRegex(ValueError, "jobs must be positive"):
            fetch_pages(str(self.source), jobs=0)

    def test_post_body(self):
        post = Page(
            "---\ntitle: A\ntags: [r-programming, python-programming]\nimage: /a.png\n---\nA",
            "blog/2025/01/one.md",
        )
        self.assertEqual(post.html, "<p>A</p>")
        self.assertEqual(post.meta["image"], "/a.png")

    def test_template_override(self):
        self.write("index.md", "title: index\ntemplate: custom.html")
        self.write("work/index.md", "title: work")
        compile_site(str(self.source), str(self.output), self.config)
        self.assertEqual((self.output / "index.html").read_text(), "custom:index")
        self.assertEqual((self.output / "work/index.html").read_text(), "main:work")
