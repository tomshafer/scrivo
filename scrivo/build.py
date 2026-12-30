"""Compile a static site from Markdown files."""

import logging
import os
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, List, Tuple

from jinja2 import Environment

from scrivo.blog import BLOG_INDEXES, blog_indexes
from scrivo.config import Config
from scrivo.mathml import render_mathml
from scrivo.ml import page_similarities
from scrivo.page import Page, load_templates_from_dir
from scrivo.utils import logtime

__all__ = [
    "compile_site",
    "fetch_pages",
    "find_pages",
    "increment_counter",
    "prepare_pages",
    "render_markdown_pages",
    "render_site",
    "symlink_directory",
]


logging.basicConfig(format="%(asctime)s %(message)s")
logger = logging.getLogger(__name__)


@logtime
def increment_counter(dest: str) -> None:
    """Increment a Siracusa-style process counter."""
    mode = "r+" if os.path.exists(dest) else "a+"
    with open(dest, mode) as f:
        contents = f.read()
        count = int(contents) if contents else 0
        logger.info("Build count: %d", count + 1)
        f.seek(0)
        f.write(str(count + 1) + "\n")
        # From SO -- need this to get correct behavior
        f.truncate()


@logtime
def find_pages(directory: str, exts: Iterable[str] = ("md",)) -> List[str]:
    """Return a list of source paths within a top-level directory.

    Args:
        directory (str): top-level directory
        exts (iterable): file extensions to search for

    Returns:
        a collection of pages to be considered for processing

    """
    suffixes = tuple("." + ext for ext in exts)
    return [
        os.path.join(pwd, file)
        for pwd, _, files in os.walk(directory)
        for file in files
        if file.lower().endswith(suffixes)
    ]


@logtime
def fetch_pages(srcdir: str, include_drafts: bool = False) -> List[Page]:
    """Return a list of Page objects for processing."""
    pages = []
    paths = find_pages(srcdir)
    paths.sort(key=lambda path: os.path.relpath(path, srcdir) in BLOG_INDEXES)
    for path in paths:
        page = Page.from_path(path, srcdir)
        if include_drafts or not page.meta["draft"]:
            pages.append(page)
    return pages


@logtime
def symlink_directory(
    source: str,
    dest: str,
    hide_prefixes: Iterable[str] = "_.",
    hide_suffixes: Iterable[str] = ("md", "draft"),
) -> None:
    """Symlink a directory tree from one location to another.

    Only files are linked; directories are created as necessary.

    Args:
        source (str): source dir
        dest (str): dest dir
        hide_prefixes (iter[str]): ignore files starting with these values
        hide_suffixes (iter[str]): ignore files ending with these values

    Matching is case-insensitive (using `.lower()`).
    """
    for pwd, _, files in os.walk(source):
        relpwd = os.path.relpath(pwd, source)
        hidden = any(
            p.lower().startswith(tuple(hide_prefixes))
            for p in relpwd.split(os.path.sep)
            if relpwd != "."
        )
        if hidden:
            continue
        files = [
            f
            for f in files
            if not f.lower().startswith(tuple(hide_prefixes))
            and not f.lower().endswith(tuple(hide_suffixes))
        ]
        if not files:
            continue
        dest_dir = os.path.join(dest, relpwd)
        os.makedirs(dest_dir, exist_ok=True)

        # TODO: Check for dead links?
        for f in files:
            src_link = os.path.abspath(os.path.join(pwd, f))
            dest_link = os.path.abspath(os.path.join(dest_dir, f))
            shutil.copy2(src_link, dest_link)


@logtime
def prepare_pages(
    config: Config, include_drafts: bool = False
) -> Tuple[List[Page], List[Page]]:
    pages = []
    indexes = {}
    for page in fetch_pages(config.site.source_dir, include_drafts):
        if page.website_path in BLOG_INDEXES:
            indexes[page.website_path] = page
        elif page.is_blog and page.meta["draft"] and not page.meta["date"]:
            logger.warning("Skipping undated draft: %s", page.website_path)
        else:
            pages.append(page)
    posts = sorted((p for p in pages if p.is_blog), key=lambda p: p.date, reverse=True)
    if posts:
        sim = page_similarities(pages)
        for post in posts:
            post.related_pages = sim[post]

    pages.extend(blog_indexes(posts, indexes, config.templates.blog))
    if config.site.math_output == "mathml":
        for page in pages:
            page.html = render_mathml(page.html, page.website_path)
    return pages, posts


@logtime
def render_markdown_pages(pages: List[Page], tmpls: Environment, cfg: Config) -> None:
    written = set()
    for page in pages:
        default = cfg.templates.blog.default if page.is_blog else cfg.templates.default
        template = tmpls.get_template(page.meta["template"] or default)
        dest = Path(cfg.site.build_dir, page.url)
        if dest in written:
            raise ValueError(f"Duplicate page: {page.url}")
        written.add(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(page.render(template), encoding="utf-8")


@logtime
def render_feeds(posts: List[Page], tmpls: Environment, cfg: Config) -> None:
    directory = Path(cfg.site.build_dir, "blog")
    feeds = cfg.templates.feeds
    posts = [p for p in posts if p.meta.get("feed", True)]
    rss = tmpls.get_template(feeds.rss)
    feed = tmpls.get_template(feeds.json)
    (directory / "feed.json").write_text(feed.render(posts=posts), encoding="utf-8")
    (directory / "rss.xml").write_text(
        rss.render(posts=posts, tag=None), encoding="utf-8"
    )
    for name, tag in feeds.tags.items():
        items = [p for p in posts if tag in p.meta["tags"]]
        (directory / name).write_text(
            rss.render(posts=items, tag=tag), encoding="utf-8"
        )


@logtime
def render_site(
    config: Config, pages: List[Page], posts: List[Page], **context: Any
) -> None:
    symlink_directory(
        source=config.site.source_dir,
        dest=config.site.build_dir,
        hide_suffixes=("md", "draft", "pxm"),
    )
    templates = load_templates_from_dir(config.templates.source_dir)
    context.update(site=config.site, build_date=datetime.now().astimezone())
    templates.globals.update(context)
    render_markdown_pages(pages, templates, config)
    render_feeds(posts, templates, config)


@logtime
def compile_site(
    source_dir: str, build_dir: str, config: Config, include_drafts: bool = False
) -> None:
    """Build a website from source.

    Args:
        source_dir (str): directory containing source files
        build_dir (str): directory in which to write output files
        config (Config): site configuration
        include_drafts (bool): include drafts in output
    """
    if not os.path.isdir(source_dir):
        raise FileNotFoundError(f"source directory {source_dir} does not exist")
    if not os.path.isdir(build_dir):
        raise FileNotFoundError(f"build directory {build_dir} does not exist")

    site = config.site._replace(source_dir=source_dir, build_dir=build_dir)
    config = config._replace(site=site)
    pages, posts = prepare_pages(config, include_drafts)
    render_site(config, pages, posts)

    # Only count full builds; here at the end
    if config.build_count_file is not None:
        path = os.path.join(
            config.site.source_dir, os.path.basename(config.build_count_file)
        )
        increment_counter(path)
