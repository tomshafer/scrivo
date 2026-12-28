"""A Page represents a single web document.

Pages originate in Markdown and are to be rendered as HTML.
"""

import os
import re
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

from jinja2 import Environment, FileSystemLoader, Template, select_autoescape
from markdown import Markdown
from markdown.extensions.footnotes import FootnoteExtension

from scrivo.markdown import YAMLMetadataExtension
from scrivo.utils import get_tz

__all__ = ["Page", "load_templates_from_dir"]


# This is the entire configuration of the Markdown parser
_footnotes = FootnoteExtension(
    UNIQUE_IDS=True,
    # https://github.com/jekyll/jekyll/issues/3751#issue-83081590
    BACKLINK_TEXT="&#8617;&#xfe0e;",
)
_md_parser = Markdown(
    output_format="html5",
    tab_length=2,
    extensions=[
        "markdown.extensions.abbr",
        "markdown.extensions.fenced_code",
        _footnotes,
        "markdown.extensions.tables",
        "markdown.extensions.codehilite",
        "markdown.extensions.smarty",
        "markdown.extensions.toc",
        "markdown.extensions.md_in_html",
        "mdx_math",
        YAMLMetadataExtension(),
    ],
    extension_configs={
        "markdown.extensions.codehilite": {"use_pygments": True, "guess_lang": False},
        "mdx_math": {"enable_dollar_delimiter": True},
    },
)


def parse_date(x: str) -> datetime:
    """Parse a date string so it is timezone aware.

    Args:
        x: A date string.

    Returns:
        The timezone-aware datetime object.

    """
    date = datetime.strptime(x, "%Y-%m-%d %I:%M %p")
    tz = get_tz()
    return date.replace(tzinfo=tz)


def set_metadata(raw_meta: Dict) -> Dict[str, Any]:
    """Ensure a Page has the minimum expected metadata.

    We currently check for:

      - title
      - date
      - modified
      - tags
      - template
      - draft

    Additional metadata is left as-is and carried through.

    Args:
        raw_meta (dict): metadata from the Markdown parser

    Returns:
        (dict[str, Any]) a dict guaranteed to have the necessary properties

    """
    meta = raw_meta.copy()
    meta.setdefault("title", None)
    meta.setdefault("template", None)
    meta["draft"] = bool(meta.get("draft"))
    for field in ("date", "modified"):
        meta[field] = parse_date(meta[field]) if meta.get(field) else None

    tags = meta.get("tags", ["miscellaneous"])
    meta["tags"] = [tags] if isinstance(tags, str) else tags or []
    return meta


def parse_markdown(source: str) -> Tuple[str, Dict]:
    """Parse a Markdown document using our custom parser.

    Args:
        source (str): the Markdown source text

    Returns:
        tuple(str, dict):
            1. the converted output as a string
            2. any extracted metadata as a dict

    """
    # Reset or we'll have leftover garbage from the previous file
    _md_parser.reset()
    html: str = _md_parser.convert(source)
    meta: Dict = set_metadata(_md_parser.metadata)  # type: ignore
    return html, meta


class Page:
    """A single page for the website.

    Args:
        source (str): Markdown page source
        website_path (str): path relative to the website root

    """

    def __init__(self, source: str, website_path: str) -> None:
        """A Page is created from a source and with a path."""
        self.source = source
        self.website_path = website_path

        # Parse the source to HTML and metadata
        if source:
            self.html, self.meta = parse_markdown(source)
        else:
            self.html, self.meta = "", set_metadata({})

        # Allow for related pages
        self.related_pages: Dict[float, Page] = {}

    def __repr__(self) -> str:
        """String representation of a Page."""
        return f"Page({self.website_path})"

    def render(self, template: Optional[Template] = None) -> str:
        """Return a rendered page as a string.

        Each single-page template provides a "content" variable that should
        be bound to the HTML for the page. All other metadata are passed as
        parameters to be used.

        Args:
            template (Template): a Jinja2 Template overriding the internal one

        Returns:
            string: the rendered Page object

        """
        if template is None:
            return self.html
        return template.render(
            content=self.html,
            slug=self.slug,
            url=self.url,
            topdir=self.rootdir,
            related_pages=self.related_pages,
            post=self,
            **self.meta,
        )

    @property
    def url(self) -> str:
        """Return the HTML-extension URL for the page."""
        return self.slug + ".html"

    @property
    def slug(self) -> str:
        """Return the no-extension slug for the page."""
        return os.path.splitext(self.website_path)[0]

    @property
    def date(self) -> datetime:
        """Return a datetime object."""
        if self.meta["date"]:
            return self.meta["date"]
        return datetime(year=2001, month=1, day=1)

    @property
    def rootdir(self) -> str:
        """Return the "root" to return to."""
        dirname = os.path.dirname(self.website_path)
        return dirname

    @property
    def is_blog(self) -> bool:
        """Does this Page look blog-related?"""
        return (
            re.fullmatch(r"blog/\d{4}/\d{2}/[^/]+\.md", self.website_path) is not None
        )

    @classmethod
    def from_path(cls, src: str, website_root: str) -> "Page":
        """Return a new Page read from a file.

        Args:
            src (str): path to the paper
            website_root (str): the local root of the website

        Return:
            (Page) a new Page object
        """
        with open(src, "r") as f:
            return Page(f.read(), os.path.relpath(src, website_root))


def _parse_page(task: Tuple[str, str, int]) -> Page:
    source, website_path, prefix = task
    _footnotes.unique_prefix = prefix
    return Page(source, website_path)


def parse_pages(paths: List[str], root: str, jobs: int) -> Iterator[Page]:
    """Parse in input order, with a separate Markdown parser in each process."""
    if jobs < 1:
        raise ValueError("jobs must be positive")
    if jobs == 1 or len(paths) < 2:
        for path in paths:
            yield Page.from_path(path, root)
        return

    def tasks() -> Iterator[Tuple[str, str, int]]:
        # Markdown increments the footnote prefix on reset for each nonempty
        # document. Reserve it in input order so workers never reuse an ID.
        for path in paths:
            source = Path(path).read_text()
            prefix = _footnotes.unique_prefix
            if source:
                _footnotes.unique_prefix += 1
            yield source, os.path.relpath(path, root), prefix

    with ProcessPoolExecutor(max_workers=min(jobs, len(paths))) as pool:
        yield from pool.map(_parse_page, tasks())


# Load templates
def load_templates_from_dir(directory: str) -> Environment:
    """Produce an Environment targeted at a directory."""
    return Environment(
        loader=FileSystemLoader(directory),
        autoescape=select_autoescape(("html", "xml")),
    )
