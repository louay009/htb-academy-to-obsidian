"""Markdown content processing and image handling."""

from __future__ import annotations

import os
from typing import Callable, Optional, Tuple

CDN_BASE = "https://cdn.services-k8s.prod.aws.htb.systems"
ACADEMY_BASE = "https://academy.hackthebox.com"


def sanitize_filename(name: str) -> str:
    for ch in r'/\?%*:|"<>':
        name = name.replace(ch, "-")
    return name.strip()


def clean_markdown(content: str) -> str:
    content = content.replace("shell-session", "shell")
    content = content.replace("powershell-session", "powershell")
    content = content.replace("cmd-session", "shell")
    content = content.replace(" [!bash!]$ ", " ")
    content = content.replace("[!bash!]$ ", "")
    content = _fix_code_fences(content)
    return content


def _fix_code_fences(content: str) -> str:
    lines = content.split("\n")
    return "\n".join(
        line.strip() if line.strip().startswith("```") else line
        for line in lines
    )


def add_title_if_missing(content: str, title: str) -> str:
    if content.lstrip().startswith("# "):
        return content
    return f"# {title}\n\n{content}"


# ── Image URL resolution ──────────────────────────────────────────────────────


def _abs_url(path: str) -> str:
    if path.startswith("http"):
        return path
    base = CDN_BASE if path.startswith("/content/") else ACADEMY_BASE
    return base + path


def fix_image_urls(content: str) -> str:
    content = _fix_markdown_images(content, lambda p: _abs_url(p))
    content = _fix_html_img_tags(content, lambda p: _abs_url(p))
    return content


def _fix_markdown_images(content: str, url_fn: Callable[[str], str]) -> str:
    result = content
    pos = 0
    while True:
        start = result.find("![", pos)
        if start == -1:
            break
        alt_end = result.find("](", start)
        if alt_end == -1:
            break
        p_start = alt_end + 2
        p_end = result.find(")", p_start)
        if p_end == -1:
            break
        path = result[p_start:p_end]
        if not path.startswith("http"):
            new_path = url_fn(path)
            result = result[:p_start] + new_path + result[p_end:]
            pos = p_start + len(new_path)
        else:
            pos = p_end + 1
    return result


def _fix_html_img_tags(content: str, url_fn: Callable[[str], str]) -> str:
    matches = _extract_img_tags(content)
    for m in reversed(matches):
        src = url_fn(m["src"])
        md = f'![{m["alt"]}]({src})'
        content = content[: m["start"]] + md + content[m["end"]:]
    return content


# ── HTML <img> parsing ────────────────────────────────────────────────────────


def _extract_img_tags(content: str) -> list[dict]:
    results: list[dict] = []
    in_fence = False
    i = 0
    while i < len(content):
        if content[i: i + 3] == "```":
            in_fence = not in_fence
            i += 3
            continue
        if in_fence:
            i += 1
            continue
        if content[i: i + 4] == "<img":
            end = _tag_end(content, i)
            if end == -1:
                break
            tag = content[i:end]
            src = _attr(tag, "src")
            if src:
                results.append(
                    {
                        "start": i,
                        "end": end,
                        "src": src,
                        "alt": _attr(tag, "alt"),
                    }
                )
            i = end
        else:
            i += 1
    return results


def _tag_end(content: str, start: int) -> int:
    i = start + 1
    while i < len(content):
        ch = content[i]
        if ch == ">":
            return i + 1
        if ch in ('"', "'"):
            q = ch
            i += 1
            while i < len(content) and content[i] != q:
                i += 1
        i += 1
    return -1


def _attr(tag: str, name: str) -> str:
    for q in ('"', "'"):
        needle = f"{name}={q}"
        idx = tag.find(needle)
        if idx != -1:
            rest = tag[idx + len(needle):]
            end = rest.find(q)
            if end != -1:
                return rest[:end]
    return ""


# ── Local image download ──────────────────────────────────────────────────────


def _detect_ext(data: bytes) -> str:
    if len(data) >= 8 and data[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if len(data) >= 2 and data[:2] == b"\xff\xd8":
        return ".jpg"
    if len(data) >= 6 and data[:3] == b"GIF" and data[3:6] in (b"87a", b"89a"):
        return ".gif"
    return ""


def download_images_locally(
    content: str,
    module_id: str,
    images_abs_dir: str,
    images_ref_prefix: str,
    fetch_fn: Callable[[str], Optional[bytes]],
    counter: int = 0,
) -> Tuple[str, int]:
    """
    Download all images in *content* to *images_abs_dir*.
    Replace references with relative paths using *images_ref_prefix*.
    Returns (updated_content, new_counter).
    """
    os.makedirs(images_abs_dir, exist_ok=True)

    # Collect markdown image positions
    md_matches: list[dict] = []
    pos = 0
    while True:
        start = content.find("![", pos)
        if start == -1:
            break
        alt_end = content.find("](", start)
        if alt_end == -1:
            break
        p_start = alt_end + 2
        p_end = content.find(")", p_start)
        if p_end == -1:
            break
        md_matches.append(
            {"p_start": p_start, "p_end": p_end, "path": content[p_start:p_end]}
        )
        pos = p_end + 1

    for m in reversed(md_matches):
        counter += 1
        url = _abs_url(m["path"])
        ref = _save_image(url, module_id, counter, images_abs_dir, images_ref_prefix, fetch_fn)
        content = content[: m["p_start"]] + ref + content[m["p_end"]:]

    # HTML img tags
    for m in reversed(_extract_img_tags(content)):
        counter += 1
        url = _abs_url(m["src"])
        ref = _save_image(url, module_id, counter, images_abs_dir, images_ref_prefix, fetch_fn)
        md = f'![{m["alt"]}]({ref})'
        content = content[: m["start"]] + md + content[m["end"]:]

    return content, counter


def _save_image(
    url: str,
    module_id: str,
    counter: int,
    images_abs_dir: str,
    images_ref_prefix: str,
    fetch_fn: Callable,
) -> str:
    orig_name = url.split("/")[-1].split("?")[0]
    ext = os.path.splitext(orig_name)[1].lower()

    data = fetch_fn(url)
    if not data:
        return url  # fallback to original URL on failure

    if not ext:
        ext = _detect_ext(data)

    fname = f"module-{module_id}-{counter:03d}{ext}"
    abs_path = os.path.join(images_abs_dir, fname)
    with open(abs_path, "wb") as f:
        f.write(data)

    # Use forward slashes for markdown compatibility on all platforms
    return f"{images_ref_prefix}/{fname}"
