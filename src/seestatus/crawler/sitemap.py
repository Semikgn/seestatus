"""sitemap.xml ayristirma (urlset ve sitemapindex, gzip dahil)."""

import gzip
import io
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Literal

MAX_DECOMPRESSED_BYTES = 20 * 1024 * 1024


@dataclass
class SitemapDoc:
    kind: Literal["urlset", "index", "invalid"]
    locs: list[str] = field(default_factory=list)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def parse_sitemap(body: bytes) -> SitemapDoc:
    if body[:2] == b"\x1f\x8b":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(body)) as f:
                body = f.read(MAX_DECOMPRESSED_BYTES + 1)
        except (OSError, EOFError):
            return SitemapDoc("invalid")
        if len(body) > MAX_DECOMPRESSED_BYTES:
            return SitemapDoc("invalid")
    try:
        root = ET.fromstring(body)
    except ET.ParseError:
        return SitemapDoc("invalid")

    root_tag = _local(root.tag)
    if root_tag == "urlset":
        kind, child_tag = "urlset", "url"
    elif root_tag == "sitemapindex":
        kind, child_tag = "index", "sitemap"
    else:
        return SitemapDoc("invalid")

    # Sadece <url>/<sitemap> altindaki dogrudan <loc>; <image:loc> gibi uzantilar atlanir.
    locs: list[str] = []
    for child in root:
        if _local(child.tag) != child_tag:
            continue
        for grand in child:
            if _local(grand.tag) == "loc" and grand.text and grand.text.strip():
                locs.append(grand.text.strip())
                break
    return SitemapDoc(kind, locs)
