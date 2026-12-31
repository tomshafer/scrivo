from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, skipUnless

from scrivo.build import compile_site, fetch_pages, prepare_pages, render_site
from scrivo.config import read_config
from scrivo.page import Page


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

    def test_blank_page_after_draft_uses_default_metadata(self):
        Page("---\ntitle: Draft\ndraft: true\ntags: [private]\n---\nBody", "draft.md")
        blank = Page(" \t\n", "blank.md")
        self.assertEqual(blank.meta, Page("", "empty.md").meta)
        self.assertEqual(blank.html, "")

    def test_math_default(self):
        self.source.mkdir()
        (self.source / "index.md").write_text("$x$ and $$x^2$$")
        pages, _ = prepare_pages(self.config)
        self.assertIn('<script type="math/tex">x</script>', pages[0].html)
        self.assertIn('type="math/tex; mode=display"', pages[0].html)

    @skipUnless(find_spec("latex2mathml"), "needs the mathml extra")
    def test_mathml(self):
        self.source.mkdir()
        source = self.source / "index.md"
        source.write_text("$x$ and $$x^2$$ and `$y$`")
        cfg = self.config._replace(site=self.config.site._replace(math_output="mathml"))
        pages, _ = prepare_pages(cfg)
        body = pages[0].html
        self.assertIn('display="inline"', body)
        self.assertIn('display="block"', body)
        self.assertIn("<msup>", body)
        self.assertIn("<code>$y$</code>", body)
        self.assertNotIn("<script", body)
        source.write_text(r"$\unknowncommand{x}$")
        with self.assertRaisesRegex(ValueError, "index.md.*unknowncommand"):
            prepare_pages(cfg)

    def test_abbreviations(self):
        body = Page("RSS and `RSS`\n\n*[RSS]: Really Simple Syndication", "a.md").html
        self.assertIn('<abbr title="Really Simple Syndication">RSS</abbr>', body)
        self.assertIn("<code>RSS</code>", body)
        self.assertEqual(Page("RSS", "b.md").html, "<p>RSS</p>")

    def test_inline_abbreviations(self):
        source = (
            "[[ICYMI]], [Remote [[SSH]]](/ssh) and [[YMMV]]. [[CI/CD]]\n\n"
            "SSH and [[SSH]]\n\n*[SSH]: Secure Shell"
        )
        self.assertEqual(
            Page(source, "a.md").html,
            '<p><abbr>ICYMI</abbr>, <a href="/ssh">Remote <abbr>SSH</abbr></a> '
            'and <abbr>YMMV</abbr>. <abbr>CI/CD</abbr></p>\n'
            '<p><abbr title="Secure Shell">SSH</abbr> and <abbr>SSH</abbr></p>',
        )

    def test_literal_brackets(self):
        source = r"\[[SSH]] `x[[i]]` $[[X]]$ [[Music][album]]" + "\n\n[album]: /music/"
        html = Page(source, "a.md").html
        self.assertNotIn("<abbr", html)
        self.assertIn("[[SSH]] <code>x[[i]]</code>", html)
        self.assertIn('<script type="math/tex">[[X]]</script>', html)
        self.assertIn('[<a href="/music/">Music</a>]', html)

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
