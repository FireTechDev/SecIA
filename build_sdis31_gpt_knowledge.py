#!/usr/bin/env python3

from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path

from build_sdis31_rag_corpus import SectionDocument, build_ft_sections, build_th_sections


DEFAULT_INPUT_DIR = Path("output/sdis31-cache-rag/sdis-31")
DEFAULT_OUTPUT_DIR = Path("gpt-upload-pack-v2/knowledge")

THEORY_GROUPS = [
    ("01_theorie_organisation_semiologie_bilans.md", "Theorie: organisation, semiologie et bilans", {1, 2, 3, 4}),
    ("02_theorie_respiratoire_circulatoire.md", "Theorie: detresses respiratoires et circulatoires", {5, 6}),
    ("03_theorie_neurologique_pathologies_diverses.md", "Theorie: neurologique et pathologies diverses", {7, 8, 9, 10}),
    ("04_theorie_intoxications_circonstances.md", "Theorie: intoxications et circonstances", {11, 12}),
    ("05_theorie_peau_obstetrique.md", "Theorie: peau, grossesse, accouchement et nouveau-ne", {13, 14}),
    ("06_theorie_traumatologie_secours_routier.md", "Theorie: traumatologie et secours routier", {15, 16}),
    ("07_theorie_immobilisation_hygiene_smv.md", "Theorie: immobilisation, hygiene et situations multiples", {17, 18, 19}),
    ("08_theorie_pediatrie_geriatrie.md", "Theorie: pediatrie et geriatrie", {20, 21}),
]

FT_GROUPS = [
    ("09_ft_relationnel.md", "Fiches techniques: relationnel", {"P"}),
    ("10_ft_hygiene.md", "Fiches techniques: hygiene", {"H"}),
    ("11_ft_gestes_urgence.md", "Fiches techniques: gestes d'urgence", {"G"}),
    ("12_ft_mesures_bilans.md", "Fiches techniques: mesures et bilans", {"M"}),
    ("13_ft_relevage_transport.md", "Fiches techniques: relevage et transport", {"D"}),
    ("14_ft_immobilisation_extraction.md", "Fiches techniques: immobilisation et extraction", {"I"}),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Build a GPT-knowledge pack optimized for ChatGPT uploads.")
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args()


def clean_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def dedupe_keep_order(values: list[str]) -> list[str]:
    output: list[str] = []
    seen: set[str] = set()
    for value in values:
        normalized = value.casefold()
        if not value or normalized in seen:
            continue
        seen.add(normalized)
        output.append(value)
    return output


def section_repere_terms(section: SectionDocument) -> list[str]:
    terms: list[str] = []
    terms.append(f"{section.section_code} {section.section_title}".strip())
    terms.append(section.section_title)
    if section.chapter_title:
        terms.append(section.chapter_title)
    for item in section.outline:
        title = clean_text(str(item.get("title", "")))
        if title:
            terms.append(title)
    return dedupe_keep_order([clean_text(term) for term in terms if clean_text(term)])


def format_section(section: SectionDocument) -> str:
    lines: list[str] = []
    lines.append(f"## {section.section_code} {section.section_title}".strip())
    lines.append("")
    if section.chapter_title:
        lines.append(f"Chapitre: {section.chapter_title}")
    lines.append(f"Livre: {section.book_title}")
    lines.append(f"Public: {section.audience}")
    reperes = section_repere_terms(section)
    if reperes:
        lines.append("Reperes de recherche: " + " | ".join(reperes))
    if section.references:
        lines.append("Renvois internes: " + ", ".join(section.references))
    lines.append("")
    lines.append(section.text.strip())
    lines.append("")
    return "\n".join(lines)


def write_group_file(path: Path, title: str, sections: list[SectionDocument]) -> None:
    lines = [f"# {title}", ""]
    for section in sections:
        lines.append(format_section(section))
    path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def build_index(sections: list[SectionDocument], output_path: Path) -> None:
    by_topic: dict[str, list[SectionDocument]] = defaultdict(list)
    for section in sections:
        if section.book == "theorie":
            topic = f"Chapitre {section.chapter_number}: {section.chapter_title}"
        else:
            topic = f"Groupe {section.group_code}: fiches techniques"
        by_topic[topic].append(section)

    lines = [
        "# Index de recherche du corpus SDIS 31",
        "",
        "Ce fichier sert de repere de recherche pour les requetes courtes. Il ne contient pas de doctrine supplementaire.",
        "",
    ]
    for topic in sorted(by_topic):
        lines.append(f"## {topic}")
        lines.append("")
        for section in sorted(by_topic[topic], key=lambda item: item.section_code):
            lines.append(f"- {section.section_code} {section.section_title}")
            reperes = section_repere_terms(section)
            if reperes:
                lines.append(f"Reperes: {' | '.join(reperes[:10])}")
        lines.append("")
    output_path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    input_dir = args.input_dir.resolve()
    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    theory_sections = build_th_sections(input_dir)
    ft_sections = build_ft_sections(input_dir)
    all_sections = theory_sections + ft_sections

    build_index(all_sections, output_dir / "00_index_corpus.md")

    for filename, title, chapters in THEORY_GROUPS:
        group = [
            section
            for section in theory_sections
            if section.chapter_number in chapters
        ]
        group.sort(key=lambda item: item.section_code)
        write_group_file(output_dir / filename, title, group)

    for filename, title, groups in FT_GROUPS:
        group = [
            section
            for section in ft_sections
            if section.group_code in groups
        ]
        group.sort(key=lambda item: item.section_code)
        write_group_file(output_dir / filename, title, group)

    print(f"Wrote GPT knowledge pack to {output_dir}")
    print(f"Files: {len(list(output_dir.glob('*.md')))}")
    print(f"Sections: {len(all_sections)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
