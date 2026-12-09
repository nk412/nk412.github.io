#!/usr/bin/env python3
# /// script
# requires-python = ">=3.10"
# dependencies = ["markdown", "pillow>=11.2"]
# ///
"""Build static site from markdown posts."""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

# Add tools directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from md2html import parse_metadata, convert_markdown_to_html, inject_date, HTML_TEMPLATE
from directives import process_directives
from feed import build_feed

ROOT = Path(__file__).parent.parent
SRC_POSTS = ROOT / "src" / "posts"
OUT_POSTS = ROOT / "posts"
SRC_PHOTOBLOG = ROOT / "src" / "photoblog"
OUT_PHOTOBLOG = ROOT / "photoblog"
SRC_INDEX = ROOT / "src" / "index.html"
OUT_INDEX = ROOT / "index.html"
OUT_FEED = ROOT / "feed.xml"

REQUIRED_FIELDS = ["title", "date"]


@dataclass
class Post:
    """A parsed post with metadata and content."""
    path: Path
    metadata: dict[str, str]
    content: str  # markdown initially, HTML after transform


def is_true(metadata: dict, key: str) -> bool:
    """Check if a metadata key is truthy (present without value, or value is 'true')."""
    return metadata.get(key, "false").lower() == "true"


# --- Pipeline functions ---

def parse_post(md_path: Path) -> Post | None:
    """Read file and extract metadata. Returns None for drafts."""
    md_content = md_path.read_text(encoding="utf-8")
    metadata, content = parse_metadata(md_content)

    if is_true(metadata, "draft"):
        print(f"  {md_path.name} (draft, skipped)")
        return None

    return Post(path=md_path, metadata=metadata, content=content)


def validate_post(post: Post) -> None:
    """Validate required fields. Exits on failure."""
    missing = [f for f in REQUIRED_FIELDS if not post.metadata.get(f)]
    if missing:
        print(f"Error: {post.path.name} missing required fields: {', '.join(missing)}")
        sys.exit(1)


def transform_content(post: Post) -> Post:
    """Apply all content transformations: directives -> markdown -> lazy loading."""
    content = post.content

    # Process inline directives (::image:, ::image-sq:, etc.)
    content = process_directives(content, post.path.stem)

    # Convert markdown to HTML
    content = convert_markdown_to_html(content)

    # Lazy loading for images
    if is_true(post.metadata, "lazy"):
        content = content.replace("<img ", '<img loading="lazy" ')

    return Post(path=post.path, metadata=post.metadata, content=content)


def render_html(post: Post, back_section: str = "posts") -> str:
    """Apply HTML template to post."""
    container_class = " wide" if is_true(post.metadata, "wide") else ""
    body_classes = []
    if is_true(post.metadata, "essay"):
        body_classes.append("essay")
    if post.metadata.get("theme"):
        body_classes.append(f"theme-{post.metadata['theme']}")
    body_class = f' class="{" ".join(body_classes)}"' if body_classes else ""
    content = inject_date(post.content, format_date(post.metadata["date"]))
    return HTML_TEMPLATE.format(
        title=post.metadata["title"],
        content=content,
        container_class=container_class,
        body_class=body_class,
        back_section=back_section,
    )


def write_post(html: str, out_path: Path) -> None:
    """Write HTML to disk."""
    out_path.write_text(html, encoding="utf-8")


def post_to_index_entry(post: Post, filename: str, section: str) -> dict:
    """Extract index entry data from a post."""
    return {
        "title": post.metadata["title"],
        "date": post.metadata["date"],
        "filename": filename,
        "section": section,
        "content": post.content,
        "summary": post.metadata.get("summary"),
        "type": post.metadata.get("type"),
        "unlisted": is_true(post.metadata, "unlisted"),
    }


# --- Index generation ---

def format_date(date_str: str) -> str:
    """Convert YYYYMMDD to DD/MM/YYYY."""
    return f"{date_str[6:8]}/{date_str[4:6]}/{date_str[:4]}"


def generate_post_list(posts: list[dict], url_prefix: str = "posts") -> str:
    """Generate HTML for post list, sorted by date descending."""
    sorted_posts = sorted(posts, key=lambda p: p["date"], reverse=True)
    lines = ['        <div class="listing">']
    for post in sorted_posts:
        date_formatted = format_date(post["date"])
        type_suffix = f' <span style="color: #999;">({post["type"]})</span>' if post["type"] else ""
        lines.append(
            f'        <small style="font-family: monospace; color: #999;">{date_formatted}</small> '
            f'/ <a href="{url_prefix}/{post["filename"]}">{post["title"]}</a>{type_suffix}<br>'
        )
    lines.append('        </div>')
    return "\n".join(lines)


def build_index(posts: list[dict], photoblog: list[dict]) -> None:
    """Build index.html from template."""
    template = SRC_INDEX.read_text(encoding="utf-8")
    post_list = generate_post_list(posts)
    photoblog_list = generate_post_list(photoblog, url_prefix="photoblog")
    html = template.replace("<!-- POSTS -->", post_list + "\n")
    html = html.replace("<!-- PHOTOBLOG -->", photoblog_list + "\n")
    OUT_INDEX.write_text(html, encoding="utf-8")
    print(f"  index.html updated with {len(posts)} post(s) and {len(photoblog)} photoblog(s)")


# --- Main ---

def build_posts(src_dir: Path, out_dir: Path, label: str, back_section: str = "posts") -> list[dict]:
    """Build posts from a source directory. Returns index entries."""
    print(f"Building {label}...")
    out_dir.mkdir(exist_ok=True)

    md_files = list(src_dir.glob("*.md"))
    if not md_files:
        print(f"  No markdown files found in {src_dir}")
        return []

    index_entries = []
    for md_path in md_files:
        # Parse
        post = parse_post(md_path)
        if not post:
            continue

        # Validate
        validate_post(post)

        # Transform
        post = transform_content(post)

        # Render
        html = render_html(post, back_section=back_section)

        # Write
        out_path = out_dir / md_path.with_suffix(".html").name
        write_post(html, out_path)
        print(f"  {md_path.name} -> {out_path.name}")

        # Collect for index
        index_entries.append(post_to_index_entry(post, out_path.name, back_section))

    return index_entries


def filter_listed(entries: list[dict], include_unlisted: bool) -> list[dict]:
    """Filter entries based on unlisted status."""
    listed = []
    for entry in entries:
        if not entry["unlisted"]:
            listed.append(entry)
        elif include_unlisted:
            listed.append({**entry, "type": "unlisted"})
        else:
            print(f"  Skipping {entry['filename']} (unlisted)")
    return listed


def main(include_unlisted: bool = False):
    # Build posts
    post_entries = build_posts(SRC_POSTS, OUT_POSTS, "posts", back_section="posts")

    # Build photoblog
    photoblog_entries = build_posts(SRC_PHOTOBLOG, OUT_PHOTOBLOG, "photoblog", back_section="photoblog")

    # Build index
    print("\nBuilding index...")
    listed_posts = filter_listed(post_entries, include_unlisted)
    listed_photoblog = filter_listed(photoblog_entries, include_unlisted)
    build_index(listed_posts, listed_photoblog)

    print("\nBuilding feed...")
    build_feed(post_entries + photoblog_entries, OUT_FEED)

    print("\nDone!")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build static site")
    parser.add_argument(
        "--include-unlisted",
        action="store_true",
        help="Include posts with list: false in the index",
    )
    args = parser.parse_args()
    main(include_unlisted=args.include_unlisted)
