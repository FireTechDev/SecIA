#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable, Optional


DEFAULT_INPUT_DIR = Path("output/sdis31-cache-rag/sdis-31")
DEFAULT_OUTPUT_DIR = Path("output/sdis31-rag")
BASE_URL = "https://spf-editions.fr/sdis-31"


@dataclass
class SectionMeta:
    anchor: str
    scroll_anchor: str
    code: str
    title: str
    audience: str
    book: str
    group_code: Optional[str] = None
    chapter_title: Optional[str] = None
    outline: list[dict[str, object]] = field(default_factory=list)


@dataclass
class ChunkRecord:
    chunk_id: str
    book: str
    book_title: str
    source_html: str
    source_url: str
    section_anchor: str
    scroll_anchor: str
    section_code: str
    section_title: str
    audience: str
    group_code: Optional[str]
    chapter_title: Optional[str]
    part: int
    parts_total: int
    chars: int
    references: list[str]
    outline: list[dict[str, object]]
    text: str


@dataclass
class SectionDocument:
    book: str
    book_title: str
    source_html: str
    source_url: str
    section_anchor: str
    scroll_anchor: str
    section_code: str
    section_title: str
    audience: str
    group_code: Optional[str]
    chapter_title: Optional[str]
    chapter_number: Optional[int]
    references: list[str]
    outline: list[dict[str, object]]
    text: str


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a RAG-ready SDIS 31 corpus from extracted HTML.")
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--max-chars", type=int, default=4500)
    parser.add_argument("--min-chars", type=int, default=1400)
    return parser.parse_args()


class RichTextExtractor(HTMLParser):
    BLOCK_TAGS = {
        "address",
        "article",
        "blockquote",
        "br",
        "caption",
        "dd",
        "div",
        "dl",
        "dt",
        "figcaption",
        "figure",
        "footer",
        "form",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "main",
        "nav",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "tbody",
        "td",
        "tfoot",
        "th",
        "thead",
        "tr",
        "ul",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        if tag in {"script", "style"}:
            self.ignored_depth += 1
            return
        if self.ignored_depth:
            return
        if tag == "li":
            self.parts.append("\n- ")
        elif tag == "br":
            self.parts.append("\n")
        elif tag == "td":
            self.parts.append(" ")
        elif tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"}:
            self.ignored_depth = max(0, self.ignored_depth - 1)
            return
        if self.ignored_depth:
            return
        if tag in {"p", "div", "li", "ul", "ol", "table", "tr", "section", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self.ignored_depth:
            return
        if not data.strip():
            if data.count("\n"):
                self.parts.append("\n")
            return
        self.parts.append(data)

    def get_text(self) -> str:
        text = "".join(self.parts)
        text = text.replace("\xa0", " ")
        text = re.sub(r"[ \t\r\f\v]+", " ", text)
        text = re.sub(r" *\n *", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r" +([,;:.!?])", r"\1", text)
        return text.strip()


def html_to_text(html_fragment: str) -> str:
    parser = RichTextExtractor()
    parser.feed(html_fragment)
    return parser.get_text()


def clean_fragment(fragment: str) -> str:
    return html_to_text(fragment).replace("\n", " ").strip()


def audience_from_class(class_name: str) -> str:
    lowered = class_name.lower()
    if "chef-a" in lowered or "chefagres" in lowered:
        return "chef_agres"
    if "appro" in lowered:
        return "approfondissement"
    if "vsav" in lowered:
        return "vsav"
    return "prompt"


def load_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def parse_th_chapter_titles(summary_html: str) -> dict[str, str]:
    pattern = re.compile(
        r'<div id="open-som-(?P<index>\d+)"[^>]*>.*?'
        r'<p class="som-bloc-num-TH">Chap\.\s*&nbsp;(?P<number>\d+)</p>.*?'
        r'<p class="som-bloc-txt-TH">(?P<title>.*?)</p>',
        re.S,
    )
    output: dict[str, str] = {}
    for match in pattern.finditer(summary_html):
        output[match.group("number")] = clean_fragment(match.group("title"))
    return output


def parse_th_summary(summary_html: str) -> dict[str, SectionMeta]:
    chapter_titles = parse_th_chapter_titles(summary_html)
    summary: dict[str, SectionMeta] = {}

    link_pattern = re.compile(
        r'<a href="(?:SUAP_2022_tome_1_TH_web(?:\.html)?#|#)(?P<anchor>chap(?:-p)?-\d+-\d+)"[^>]*>\s*'
        r'<p class="(?P<class_name>[^"]+)">(?P<title>.*?)</p>',
        re.S,
    )
    for match in link_pattern.finditer(summary_html):
        anchor = match.group("anchor")
        if anchor in summary:
            continue
        number_match = re.search(r"chap(?:-p)?-(\d+)-", anchor)
        chapter_number = number_match.group(1) if number_match else None
        title = clean_fragment(match.group("title"))
        summary[anchor] = SectionMeta(
            anchor=anchor,
            scroll_anchor=anchor,
            code="",
            title=title,
            audience=audience_from_class(match.group("class_name")),
            book="theorie",
            chapter_title=chapter_titles.get(chapter_number),
        )

    detailed_pattern = re.compile(
        r'<a href="#(?P<anchor>chap(?:-p)?-\d+-\d+)"[^>]*>(?P<body>.*?)</a>',
        re.S,
    )
    for match in detailed_pattern.finditer(summary_html):
        anchor = match.group("anchor")
        body = match.group("body")
        outline = []
        for item in re.finditer(r'<p class="(?P<class_name>tdm-(?P<level>[123])-[^"]+)">(?P<title>.*?)</p>', body, re.S):
            outline.append(
                {
                    "level": int(item.group("level")),
                    "title": clean_fragment(item.group("title")),
                    "audience": audience_from_class(item.group("class_name")),
                }
            )
        if anchor in summary:
            summary[anchor].outline = outline
            if outline and not summary[anchor].title:
                summary[anchor].title = outline[0]["title"]
    return summary


def parse_ft_summary(summary_html: str) -> dict[str, SectionMeta]:
    output: dict[str, SectionMeta] = {}
    pattern = re.compile(
        r'<a href\s*=\s*"#(?P<anchor>bandeau-(?P<section>[A-Z]-\d{2}))">\s*'
        r'<div class="(?P<line_class>[^"]+)">\s*'
        r'<div class="sommaire-bloc-num-FT">(?P<code>.*?)</div>\s*'
        r'<div class="(?P<title_class>[^"]+)">(?P<title>.*?)</div>',
        re.S,
    )
    for match in pattern.finditer(summary_html):
        anchor = match.group("section")
        code = clean_fragment(match.group("code"))
        title = clean_fragment(match.group("title"))
        audience = audience_from_class(" ".join([match.group("line_class"), match.group("title_class")]))
        output[anchor] = SectionMeta(
            anchor=anchor,
            scroll_anchor=f"bandeau-{anchor}",
            code=code,
            title=title,
            audience=audience,
            book="fiches_techniques",
            group_code=code.split(".", 1)[0],
        )
    return output


def parse_section_blocks(html: str, pattern: re.Pattern[str]) -> list[tuple[str, str]]:
    matches = list(pattern.finditer(html))
    sections: list[tuple[str, str]] = []
    for index, match in enumerate(matches):
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(html)
        sections.append((match.group("anchor"), html[start:end]))
    return sections


def parse_th_chapter_blocks(html: str) -> list[tuple[int, str]]:
    pattern = re.compile(
        r'<!-- chapitre (?P<number>\d+) contenu -->\s*'
        r'<div id="contenu-chap-(?P=number)" class="contenu-chapitre-TH">',
        re.S,
    )
    matches = list(pattern.finditer(html))
    blocks: list[tuple[int, str]] = []
    for match in matches:
        chapter_number = int(match.group("number"))
        div_start = html.find('<div id="contenu-chap-', match.start())
        end_marker = f"<!-- chapitre {chapter_number} contenu -->"
        end = html.find(end_marker, div_start + 1)
        if div_start == -1 or end == -1:
            continue
        blocks.append((chapter_number, html[div_start:end]))
    return blocks


def extract_header_from_th(html: str) -> tuple[str, str]:
    code_match = re.search(r'<(?:div|p) class="bloc-num-TH">(.*?)</(?:div|p)>', html, re.S)
    title_match = re.search(r'<(?:div|p) class="titre-chap-TH">(.*?)</(?:div|p)>', html, re.S)
    code = clean_fragment(code_match.group(1)) if code_match else ""
    title = clean_fragment(title_match.group(1)) if title_match else ""
    return code, title


def extract_header_from_ft(html: str) -> tuple[str, str, str]:
    code = clean_fragment(re.search(r'<p class="bloc-num-FT">(.*?)</p>', html, re.S).group(1))
    title_match = re.search(r'<p class="(?P<class_name>titre-chapitre-[^"]+)">(.*?)</p>', html, re.S)
    title = clean_fragment(title_match.group(2))
    audience = audience_from_class(title_match.group("class_name"))
    return code, title, audience


def extract_references(html: str) -> list[str]:
    refs = []
    for match in re.finditer(r'href="([^"]+)"', html):
        href = match.group(1).strip()
        if href.startswith("#"):
            refs.append(href[1:])
        elif "#tag-list-" in href:
            refs.append(href.split("#", 1)[1].replace("tag-list-", ""))
        elif "#chap-" in href or "#chap-p-" in href or "#bandeau-" in href:
            refs.append(href.split("#", 1)[1])
    return sorted(dict.fromkeys(refs))


def split_long_unit(text: str, max_chars: int) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    sentences = re.split(r"(?<=[.!?])\s+", text)
    parts: list[str] = []
    current = ""
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        candidate = f"{current} {sentence}".strip()
        if current and len(candidate) > max_chars:
            parts.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        parts.append(current)
    if not parts:
        parts = [text]
    final_parts: list[str] = []
    for part in parts:
        if len(part) <= max_chars:
            final_parts.append(part)
            continue
        for i in range(0, len(part), max_chars):
            final_parts.append(part[i : i + max_chars].strip())
    return [part for part in final_parts if part]


def chunk_text(text: str, max_chars: int, min_chars: int) -> list[str]:
    paragraphs = [part.strip() for part in re.split(r"\n{2,}", text) if part.strip()]
    chunks: list[str] = []
    current_parts: list[str] = []
    current_length = 0

    def flush() -> None:
        nonlocal current_parts, current_length
        if current_parts:
            chunks.append("\n\n".join(current_parts).strip())
            current_parts = []
            current_length = 0

    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            flush()
            chunks.extend(split_long_unit(paragraph, max_chars))
            continue
        projected = current_length + (2 if current_parts else 0) + len(paragraph)
        if current_parts and projected > max_chars and current_length >= min_chars:
            flush()
        current_parts.append(paragraph)
        current_length += (2 if current_length else 0) + len(paragraph)
    flush()
    return chunks or [text.strip()]


def build_th_sections(input_dir: Path) -> list[SectionDocument]:
    content_path = input_dir / "instance_content/html/SUAP_2022_tome_1_TH_web.html"
    summary_path = input_dir / "instance_content/html/SUAP_2022_tome_1_TH_web_sommaire.html"
    content_html = load_text(content_path)
    summary_html = load_text(summary_path)
    summary = parse_th_summary(summary_html)

    documents: list[SectionDocument] = []
    chapter_blocks = parse_th_chapter_blocks(content_html)
    section_pattern = re.compile(r'<div id="(?P<anchor>chap(?:-p)?-\d+-\d+)" class="section-level-2">')

    for chapter_number, chapter_html in chapter_blocks:
        sections = parse_section_blocks(chapter_html, section_pattern)
        for anchor, section_html in sections:
            meta = summary.get(anchor)
            code, title = extract_header_from_th(section_html)
            if not meta:
                meta = SectionMeta(
                    anchor=anchor,
                    scroll_anchor=anchor,
                    code=code,
                    title=title,
                    audience="prompt",
                    book="theorie",
                    chapter_title=str(chapter_number),
                )
            meta.code = code or meta.code
            meta.title = title or meta.title

            refs = [ref for ref in extract_references(section_html) if ref not in {anchor, meta.scroll_anchor}]
            source_url = f"{BASE_URL}/livre/SUAP_2022_tome_1_TH_web#{meta.scroll_anchor}"
            documents.append(
                SectionDocument(
                    book="theorie",
                    book_title="SUAP 2022 Tome 1 - Théorie",
                    source_html=str(content_path),
                    source_url=source_url,
                    section_anchor=anchor,
                    scroll_anchor=meta.scroll_anchor,
                    section_code=meta.code,
                    section_title=meta.title,
                    audience=meta.audience,
                    group_code=None,
                    chapter_title=meta.chapter_title,
                    chapter_number=chapter_number,
                    references=refs,
                    outline=meta.outline,
                    text=html_to_text(section_html),
                )
            )
    return documents


def build_ft_sections(input_dir: Path) -> list[SectionDocument]:
    content_path = input_dir / "instance_content/html/SUAP_2022_tome_2_FT_web.html"
    summary_path = input_dir / "instance_content/html/SUAP_2022_tome_2_FT_web_sommaire.html"
    content_html = load_text(content_path)
    summary_html = load_text(summary_path)
    summary = parse_ft_summary(summary_html)

    sections = parse_section_blocks(
        content_html,
        re.compile(r'<div id="(?P<anchor>[A-Z]-\d{2})" class="fiche-[A-Z]">'),
    )

    documents: list[SectionDocument] = []
    for anchor, section_html in sections:
        meta = summary.get(anchor)
        code, title, audience = extract_header_from_ft(section_html)
        if not meta:
            meta = SectionMeta(
                anchor=anchor,
                scroll_anchor=f"bandeau-{anchor}",
                code=code,
                title=title,
                audience=audience,
                book="fiches_techniques",
                group_code=code.split(".", 1)[0],
            )
        meta.code = code or meta.code
        meta.title = title or meta.title
        meta.audience = audience or meta.audience
        meta.group_code = meta.group_code or code.split(".", 1)[0]

        refs = [ref for ref in extract_references(section_html) if ref not in {anchor, meta.scroll_anchor}]
        source_url = f"{BASE_URL}/livre/SUAP_2022_tome_2_FT_web#{meta.scroll_anchor}"
        documents.append(
            SectionDocument(
                book="fiches_techniques",
                book_title="SUAP 2022 Tome 2 - Fiches techniques",
                source_html=str(content_path),
                source_url=source_url,
                section_anchor=anchor,
                scroll_anchor=meta.scroll_anchor,
                section_code=meta.code,
                section_title=meta.title,
                audience=meta.audience,
                group_code=meta.group_code,
                chapter_title=None,
                chapter_number=None,
                references=refs,
                outline=[],
                text=html_to_text(section_html),
            )
        )
    return documents


def build_th_records(input_dir: Path, max_chars: int, min_chars: int) -> list[ChunkRecord]:
    documents = build_th_sections(input_dir)
    records: list[ChunkRecord] = []
    for document in documents:
        chunks = chunk_text(document.text, max_chars=max_chars, min_chars=min_chars)
        for index, chunk in enumerate(chunks, start=1):
            records.append(
                ChunkRecord(
                    chunk_id=f"th-{document.section_anchor}-{index:02d}",
                    book=document.book,
                    book_title=document.book_title,
                    source_html=document.source_html,
                    source_url=document.source_url,
                    section_anchor=document.section_anchor,
                    scroll_anchor=document.scroll_anchor,
                    section_code=document.section_code,
                    section_title=document.section_title,
                    audience=document.audience,
                    group_code=document.group_code,
                    chapter_title=document.chapter_title,
                    part=index,
                    parts_total=len(chunks),
                    chars=len(chunk),
                    references=document.references,
                    outline=document.outline,
                    text=chunk,
                )
            )
    return records


def build_ft_records(input_dir: Path, max_chars: int, min_chars: int) -> list[ChunkRecord]:
    documents = build_ft_sections(input_dir)
    records: list[ChunkRecord] = []
    for document in documents:
        chunks = chunk_text(document.text, max_chars=max_chars, min_chars=min_chars)
        for index, chunk in enumerate(chunks, start=1):
            records.append(
                ChunkRecord(
                    chunk_id=f"ft-{document.section_anchor}-{index:02d}",
                    book=document.book,
                    book_title=document.book_title,
                    source_html=document.source_html,
                    source_url=document.source_url,
                    section_anchor=document.section_anchor,
                    scroll_anchor=document.scroll_anchor,
                    section_code=document.section_code,
                    section_title=document.section_title,
                    audience=document.audience,
                    group_code=document.group_code,
                    chapter_title=document.chapter_title,
                    part=index,
                    parts_total=len(chunks),
                    chars=len(chunk),
                    references=document.references,
                    outline=document.outline,
                    text=chunk,
                )
            )
    return records


def write_jsonl(path: Path, records: Iterable[ChunkRecord]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(asdict(record), ensure_ascii=False) + "\n")


def write_markdown(path: Path, records: Iterable[ChunkRecord]) -> None:
    lines: list[str] = []
    for record in records:
        lines.append(f"## {record.section_code} {record.section_title}")
        lines.append("")
        lines.append(f"- `chunk_id`: `{record.chunk_id}`")
        lines.append(f"- `audience`: `{record.audience}`")
        if record.chapter_title:
            lines.append(f"- `chapitre`: {record.chapter_title}")
        if record.group_code:
            lines.append(f"- `groupe`: {record.group_code}")
        lines.append(f"- `part`: {record.part}/{record.parts_total}")
        lines.append(f"- `source_url`: {record.source_url}")
        if record.references:
            lines.append(f"- `références`: {', '.join(record.references)}")
        lines.append("")
        lines.append(record.text)
        lines.append("")
    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def build_manifest(records: list[ChunkRecord]) -> dict[str, object]:
    by_book = Counter(record.book for record in records)
    by_audience = Counter(record.audience for record in records)
    unique_sections = {
        (record.book, record.section_anchor)
        for record in records
    }
    return {
        "chunk_count": len(records),
        "section_count": len(unique_sections),
        "books": dict(by_book),
        "audiences": dict(by_audience),
        "avg_chars": round(sum(record.chars for record in records) / len(records), 2) if records else 0,
        "max_chars": max((record.chars for record in records), default=0),
    }


def main() -> int:
    args = parse_args()
    input_dir = args.input_dir.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    records = build_th_records(input_dir, args.max_chars, args.min_chars)
    records.extend(build_ft_records(input_dir, args.max_chars, args.min_chars))

    records.sort(key=lambda item: item.chunk_id)

    write_jsonl(output_dir / "chunks.jsonl", records)
    write_markdown(output_dir / "theorie.md", [record for record in records if record.book == "theorie"])
    write_markdown(
        output_dir / "fiches_techniques.md",
        [record for record in records if record.book == "fiches_techniques"],
    )
    (output_dir / "manifest.json").write_text(
        json.dumps(build_manifest(records), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Wrote {len(records)} chunks to {output_dir}")
    print(f"JSONL: {output_dir / 'chunks.jsonl'}")
    print(f"Markdown: {output_dir / 'theorie.md'}")
    print(f"Markdown: {output_dir / 'fiches_techniques.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
