"""Convert the script elements emitted by mdx_math before rendering templates."""

import re
from xml.etree import ElementTree

_TEX = re.compile(
    r'<script type="math/tex(?P<block>; mode=display)?">(?P<tex>.*?)</script>',
    re.DOTALL,
)


def render_mathml(html: str, path: str) -> str:
    if not _TEX.search(html):
        return html
    try:
        from latex2mathml.converter import convert
    except ImportError as exc:
        raise RuntimeError(
            "Install scrivo[mathml] for site.math_output: mathml"
        ) from exc

    def replace(match: re.Match[str]) -> str:
        tex = match["tex"].strip()
        try:
            result = convert(tex, display="block" if match["block"] else "inline")
            # Unsupported commands can survive conversion as literal identifiers.
            root = ElementTree.fromstring(result)
            if root.find(".//{*}merror") is not None or any(
                re.match(r"\\[A-Za-z]", node.text or "")
                for node in root.iterfind(".//{*}mi")
            ):
                raise ValueError("Unsupported TeX command")
        except Exception as exc:
            raise ValueError(f"{path}: cannot convert TeX {tex!r}: {exc}") from exc
        return result

    return _TEX.sub(replace, html)
