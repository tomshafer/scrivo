"""Parse YAML configuration files."""

import os
from typing import Any, Dict, NamedTuple, Optional
from urllib.parse import urlsplit

from yaml import safe_load

__all__ = ["Config", "read_config"]


# Enforce types on the config files
class SiteConfig(NamedTuple):
    """Site YAML sub-configuration options."""

    url: str
    source_dir: str
    build_dir: str
    data: Dict[str, Any]
    math_output: str = "mathjax"

    @property
    def domain(self) -> str:
        return urlsplit(self.url).netloc


class BlogTemplatesConfig(NamedTuple):
    """Templates YAML sub-configuration options for blog components."""

    default: str
    home: str
    archives: str
    tags: str


class FeedTemplatesConfig(NamedTuple):
    """Templates YAML sub-configuration options for feeds."""

    rss: str
    json: str
    tags: Dict[str, str]


class TemplatesConfig(NamedTuple):
    """Templates YAML sub-configuration options."""

    source_dir: str
    default: str
    blog: BlogTemplatesConfig
    feeds: FeedTemplatesConfig


class Config(NamedTuple):
    """Site YAML configuration options."""

    site: SiteConfig
    templates: TemplatesConfig
    build_count_file: Optional[str]


# Apply the NamedTuples to config.yml
# FIXME: Handle missing keys in the config file
def read_config(path: str) -> Config:
    """Read in YAML configurations."""
    if not os.path.exists(path):
        raise FileNotFoundError(f'file "{path}" cannot be found')
    with open(path, "r", encoding="utf8") as fh:
        yaml: Dict[str, Any] = safe_load(fh)
    math_output = yaml["site"].get("math_output", "mathjax")
    if math_output not in ("mathjax", "mathml"):
        raise ValueError("site.math_output must be mathjax or mathml")
    return Config(
        site=SiteConfig(
            url=yaml["site"]["url"],
            source_dir=yaml["site"]["source_dir"],
            build_dir=yaml["site"]["build_dir"],
            math_output=math_output,
            data=yaml["site"].get("data", {}),
        ),
        templates=TemplatesConfig(
            source_dir=yaml["templates"]["source_dir"],
            default=yaml["templates"]["default"],
            blog=BlogTemplatesConfig(
                default=yaml["templates"]["blog"]["default"],
                home=yaml["templates"]["blog"]["home"],
                archives=yaml["templates"]["blog"]["archives"],
                tags=yaml["templates"]["blog"]["tags"],
            ),
            feeds=FeedTemplatesConfig(
                rss=yaml["templates"]["feeds"]["rss"],
                json=yaml["templates"]["feeds"]["json"],
                tags=yaml["templates"]["feeds"].get("tags", {}),
            ),
        ),
        build_count_file=yaml.get("build_count_file"),
    )
