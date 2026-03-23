#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional


DEFAULT_CACHE_ROOT = Path.home() / "Library/Application Support/Google/Chrome/Default/Service Worker/CacheStorage"
DEFAULT_OUTPUT_DIR = Path("output/sdis31-cache")
URL_PREFIX = b"https://spf-editions.fr/sdis-31/"
TARGET_URL_RE = re.compile(
    rb"https://spf-editions\.fr/sdis-31/"
    rb"(?:"
    rb"livre/[A-Za-z0-9._-]+"
    rb"|instance_content/html/[A-Za-z0-9._-]+\.html"
    rb"|manifest\.webmanifest"
    rb"|config\.js"
    rb"|version\.js"
    rb"|instance_assets/data/[A-Za-z0-9._-]+\.json"
    rb")"
)
HEADER_MARKERS = (
    b"accept-ranges",
    b"cache-control",
    b"content-length",
    b"content-encoding",
    b"content-type",
    b"date",
    b"expires",
    b"last-modified",
    b"x-cdn-cache",
    b"x-cdn-pop",
    b"x-cdn-request-id",
    b"x-powered-by",
)


@dataclass
class ExtractedEntry:
    url: str
    kind: str
    source_file: str
    output_file: str
    size: int


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract cached SDIS 31 text assets from the local Chrome Service Worker cache."
    )
    parser.add_argument(
        "--cache-root",
        type=Path,
        default=DEFAULT_CACHE_ROOT,
        help=f"Chrome Service Worker cache root (default: {DEFAULT_CACHE_ROOT})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT_DIR,
        help=f"Output directory (default: {DEFAULT_OUTPUT_DIR})",
    )
    return parser.parse_args()


def iter_cache_files(cache_root: Path) -> Iterable[Path]:
    if not cache_root.exists():
        raise FileNotFoundError(f"Cache root not found: {cache_root}")
    for path in cache_root.rglob("*"):
        if path.is_file():
            yield path


def first_url(data: bytes) -> Optional[tuple[str, int, int]]:
    match = TARGET_URL_RE.search(data)
    if not match:
        return None
    start, end = match.span()
    url = match.group(0).decode("utf-8", errors="replace")
    return url, start, end


def is_target_text_asset(url: str) -> bool:
    return any(
        (
            "/livre/" in url,
            "/instance_content/html/" in url,
            url.endswith("/config.js"),
            url.endswith("/version.js"),
            url.endswith("/manifest.webmanifest"),
            url.endswith(".json"),
        )
    )


def infer_kind(url: str, payload: bytes) -> str:
    if url.endswith(".js"):
        return "js"
    if url.endswith(".json") or url.endswith(".webmanifest"):
        return "json"
    if payload.startswith((b"<!DOCTYPE", b"<html", b"<!-- <!DOCTYPE", b"<?xml", b"<svg")):
        return "html"
    if url.endswith(".html") or "/livre/" in url or "/instance_content/html/" in url:
        return "html"
    return "text"


def find_header_boundary(data: bytes, start: int) -> int:
    tail_start = max(start, len(data) - 8192)
    tail = data[tail_start:]
    positions = []
    for marker in HEADER_MARKERS:
        pos = tail.find(marker)
        if pos != -1:
            positions.append(tail_start + pos)
    return min(positions) if positions else len(data)


def slice_json(payload: bytes) -> bytes:
    depth = 0
    in_string = False
    escaped = False
    started = False
    for i, byte in enumerate(payload):
        ch = chr(byte)
        if not started:
            if ch.isspace():
                continue
            if ch != "{":
                return payload
            started = True
            depth = 1
            continue
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return payload[: i + 1]
    return payload


def slice_html(payload: bytes, boundary: int) -> bytes:
    end_candidates = []
    for marker in (b"</html>", b"</body>"):
        pos = payload.rfind(marker)
        if pos != -1:
            end_candidates.append(pos + len(marker))
    if end_candidates:
        return payload[: max(end_candidates)]
    return payload[:boundary]


def slice_js(payload: bytes) -> bytes:
    last_semicolon = payload.rfind(b";")
    if last_semicolon != -1:
        return payload[: last_semicolon + 1]
    return payload


def clean_payload(data: bytes, url_end: int, kind: str) -> bytes:
    boundary = find_header_boundary(data, url_end)
    payload = data[url_end:boundary]
    if kind == "json":
        payload = slice_json(payload)
    elif kind == "js":
        payload = slice_js(payload)
    elif kind == "html":
        payload = slice_html(payload, len(payload))
    payload = payload.rstrip(b"\x00\r\n\t ")
    return payload


def build_output_path(output_dir: Path, url: str, kind: str) -> Path:
    relative = re.sub(r"^https://spf-editions\.fr/", "", url)
    path = output_dir / relative
    if not path.suffix:
        suffix = {
            "html": ".html",
            "js": ".js",
            "json": ".json",
        }.get(kind, ".txt")
        path = path.with_suffix(suffix)
    return path


def extract_entries(cache_root: Path, output_dir: Path) -> list[ExtractedEntry]:
    entries: list[ExtractedEntry] = []
    for source_file in iter_cache_files(cache_root):
        try:
            data = source_file.read_bytes()
        except OSError:
            continue

        url_info = first_url(data)
        if not url_info:
            continue

        url, _url_start, url_end = url_info
        if not is_target_text_asset(url):
            continue

        initial_payload = data[url_end : min(len(data), url_end + 64)]
        kind = infer_kind(url, initial_payload.lstrip())
        payload = clean_payload(data, url_end, kind)
        if not payload:
            continue

        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError:
            text = payload.decode("utf-8", errors="replace")

        output_path = build_output_path(output_dir, url, kind)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(text, encoding="utf-8")

        entries.append(
            ExtractedEntry(
                url=url,
                kind=kind,
                source_file=str(source_file),
                output_file=str(output_path),
                size=len(text.encode("utf-8")),
            )
        )
    return sorted(entries, key=lambda item: item.url)


def main() -> int:
    args = parse_args()
    output_dir = args.output_dir.resolve()
    entries = extract_entries(args.cache_root.expanduser(), output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    catalog_path = output_dir / "catalog.json"
    catalog_path.write_text(
        json.dumps([entry.__dict__ for entry in entries], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"Extracted {len(entries)} files to {output_dir}")
    print(f"Catalog: {catalog_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
