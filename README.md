# SecIA

Scripts et sorties locales pour extraire le contenu de la PWA `spf-editions.fr/sdis-31`, construire un corpus RAG propre, puis préparer un pack de connaissances prêt a uploader dans le builder GPT de ChatGPT.

## Pipeline

```bash
python3 extract_sdis31_cache.py --output-dir output/sdis31-cache-rag
python3 build_sdis31_rag_corpus.py --input-dir output/sdis31-cache-rag/sdis-31 --output-dir output/sdis31-rag
python3 build_sdis31_gpt_knowledge.py --input-dir output/sdis31-cache-rag/sdis-31 --output-dir gpt-upload-pack-v2
```

## Contenu versionne

- `extract_sdis31_cache.py`: extraction ciblee depuis le cache Chrome
- `build_sdis31_rag_corpus.py`: generation du corpus RAG et des exports Markdown
- `build_sdis31_gpt_knowledge.py`: generation du pack GPT optimise
- `output/sdis31-cache-rag/`: extraction brute des assets texte utiles
- `output/sdis31-rag/chunks.jsonl`: chunks RAG prets a indexer
- `output/sdis31-rag/theorie.md`: version Markdown du tome theorie
- `output/sdis31-rag/fiches_techniques.md`: version Markdown du tome fiches techniques
- `output/sdis31-rag/manifest.json`: statistiques de decoupage
- `gpt-upload-pack-v2/`: textes de configuration et fichiers de connaissance a uploader dans ChatGPT

## Notes

- Le pack `gpt-upload-pack-v2` est le pack recommande.
- Le GPT cible un mode strict corpus: uniquement des informations presentes dans les fichiers charges.
