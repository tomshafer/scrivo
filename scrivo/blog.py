"""Blog-specific utilities."""

from collections import defaultdict
from typing import DefaultDict, Dict, Iterator, List

from scrivo.config import BlogTemplatesConfig
from scrivo.page import Page

__all__ = ["BLOG_INDEXES", "blog_indexes"]

HOME = "blog/index.md"
ARCHIVE = "blog/archive/index.md"
TAGS = "blog/tags/index.md"
BLOG_INDEXES = (HOME, ARCHIVE, TAGS)


def blog_indexes(
    posts: List[Page], sources: Dict[str, Page], templates: BlogTemplatesConfig
) -> Iterator[Page]:
    archives: DefaultDict[str, List[Page]] = defaultdict(list)
    tags: DefaultDict[str, List[Page]] = defaultdict(list)
    for post in posts:
        archives[post.date.strftime("%Y")].append(post)
        archives[post.date.strftime("%Y/%m")].append(post)
        for tag in post.meta["tags"]:
            tags[tag].append(post)

    def index(path: str, template: str, **context) -> Page:
        page = sources.get(path) or Page("", path)
        page.meta["template"] = page.meta["template"] or template
        page.meta.update(collection=True, **context)
        return page

    yield index(HOME, templates.home, posts=posts)
    yield index(ARCHIVE, templates.archives, posts=posts, period=None)
    yield index(TAGS, templates.tags, tagged_posts=tags, tag=None)

    for period, group in archives.items():
        yield index(
            f"blog/{period}/index.html", templates.archives, posts=group, period=period
        )
    for tag, group in tags.items():
        yield index(
            f"blog/tags/{tag}/index.html",
            templates.tags,
            tagged_posts={tag: group},
            tag=tag,
        )
