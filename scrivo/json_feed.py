"""Render a JSON Feed 1.1 document when no custom template is configured."""

import json
from typing import Any, Dict, List
from urllib.parse import quote

from scrivo.config import SiteConfig
from scrivo.page import Page


def _item(post: Page, base_url: str) -> Dict[str, Any]:
    url = f"{base_url}/{quote(post.url)}"
    item: Dict[str, Any] = {"id": url, "url": url, "content_html": post.html}
    if post.meta["title"] is not None:
        item["title"] = str(post.meta["title"])
    for key in ("authors", "language", "tags"):
        if post.meta.get(key):
            item[key] = post.meta[key]
    if post.meta["date"]:
        item["date_published"] = post.meta["date"].isoformat()
    if post.meta["modified"]:
        item["date_modified"] = post.meta["modified"].isoformat()
    return item


def render_json_feed(posts: List[Page], site: SiteConfig) -> str:
    """Serialize the same ordered, filtered posts used by the RSS feed."""
    base_url = site.url.rstrip("/")
    title = site.data.get("title")
    feed: Dict[str, Any] = {
        "version": "https://jsonfeed.org/version/1.1",
        "title": str(title) if title is not None else site.domain,
        "home_page_url": site.url,
        "feed_url": f"{base_url}/blog/feed.json",
    }
    for key in ("authors", "language"):
        if site.data.get(key):
            feed[key] = site.data[key]
    feed["items"] = [_item(post, base_url) for post in posts]
    return json.dumps(feed, ensure_ascii=False, indent=2)
