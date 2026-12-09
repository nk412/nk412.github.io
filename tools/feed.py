"""Generate an RSS 2.0 feed from built posts."""

import html
import re
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import urljoin
from xml.sax.saxutils import escape

SITE_URL = "https://nk412.com/"
FEED_TITLE = "nk412"
FEED_DESCRIPTION = "Posts and photo essays from nk412.com"

SUMMARY_MAX_CHARS = 300
SUMMARY_MIN_CHARS = 80

DEK = re.compile(r'<p class="dek">(.*?)</p>', re.S)
PARAGRAPH = re.compile(r"<p\b[^>]*>(.*?)</p>", re.S)
FIRST_IMAGE = re.compile(r'<img\b[^>]*\bsrc="([^"]*)"')
TAG = re.compile(r"<[^>]+>")


def plain_text(fragment: str) -> str:
    return " ".join(html.unescape(TAG.sub("", fragment)).split())


def truncate(text: str) -> str:
    if len(text) <= SUMMARY_MAX_CHARS:
        return text
    return text[:SUMMARY_MAX_CHARS].rsplit(" ", 1)[0].rstrip(",;:.") + "…"


def summary_text(entry: dict) -> str:
    """Pick @@summary, else the dek, else the first paragraph long enough to be prose."""
    if entry["summary"]:
        return entry["summary"]
    dek = DEK.search(entry["content"])
    if dek:
        return truncate(plain_text(dek.group(1)))
    for match in PARAGRAPH.finditer(entry["content"]):
        text = plain_text(match.group(1))
        if len(text) >= SUMMARY_MIN_CHARS:
            return truncate(text)
    return ""


def summary_html(entry: dict, url: str) -> str:
    """A lead image (for reader thumbnails) followed by the summary text."""
    parts = []
    image = FIRST_IMAGE.search(entry["content"])
    if image:
        parts.append(f'<p><img src="{urljoin(url, image.group(1))}" /></p>')
    text = summary_text(entry)
    if text:
        parts.append(f"<p>{html.escape(text, quote=False)}</p>")
    return "".join(parts)


def rfc822_date(date_str: str) -> str:
    """Convert YYYYMMDD to an RFC 822 date, as RSS requires."""
    date = datetime.strptime(date_str, "%Y%m%d").replace(tzinfo=timezone.utc)
    return format_datetime(date)


def render_item(entry: dict) -> str:
    url = urljoin(SITE_URL, f'{entry["section"]}/{entry["filename"]}')
    return (
        "    <item>\n"
        f"      <title>{escape(entry['title'])}</title>\n"
        f"      <link>{url}</link>\n"
        f'      <guid isPermaLink="true">{url}</guid>\n'
        f"      <pubDate>{rfc822_date(entry['date'])}</pubDate>\n"
        f"      <description>{escape(summary_html(entry, url))}</description>\n"
        "    </item>"
    )


def build_feed(entries: list[dict], out_path: Path) -> None:
    """Write feed.xml with every listed entry, newest first."""
    listed = sorted(
        (e for e in entries if not e["unlisted"]),
        key=lambda e: e["date"],
        reverse=True,
    )
    feed_url = urljoin(SITE_URL, out_path.name)
    last_build = rfc822_date(listed[0]["date"]) if listed else ""
    items = "\n".join(render_item(e) for e in listed)
    xml = f"""\
<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>{escape(FEED_TITLE)}</title>
    <link>{SITE_URL}</link>
    <description>{escape(FEED_DESCRIPTION)}</description>
    <language>en</language>
    <lastBuildDate>{last_build}</lastBuildDate>
    <atom:link href="{feed_url}" rel="self" type="application/rss+xml" />
{items}
  </channel>
</rss>
"""
    out_path.write_text(xml, encoding="utf-8")
    print(f"  {out_path.name} written with {len(listed)} item(s)")
