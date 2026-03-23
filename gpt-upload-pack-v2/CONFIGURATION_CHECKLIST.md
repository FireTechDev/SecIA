# Configuration GPT v2

## Principe

Ce pack v2 remplace l'ancien pack centré sur 2 gros fichiers Markdown.

Il améliore la récupération dans ChatGPT en :

- supprimant les gros fichiers trop bruités ;
- découpant le corpus en fichiers thématiques plus petits ;
- ajoutant un index de recherche purement issu du corpus.

## Important

Avant upload :

- supprime tous les anciens fichiers de connaissance du brouillon GPT ;
- n'utilise pas en même temps l'ancien pack et ce pack v2.

## Champs du brouillon GPT

### Nom

Colle le contenu de `NAME.txt`.

### Description

Colle le contenu de `DESCRIPTION.txt`.

### Instructions

Colle le contenu de `INSTRUCTIONS.txt`.

### Amorces de conversation

Prends les 4 lignes de `CONVERSATION_STARTERS.txt`.

## Base de connaissances

Téléverse exactement ces 15 fichiers :

- `knowledge/00_index_corpus.md`
- `knowledge/01_theorie_organisation_semiologie_bilans.md`
- `knowledge/02_theorie_respiratoire_circulatoire.md`
- `knowledge/03_theorie_neurologique_pathologies_diverses.md`
- `knowledge/04_theorie_intoxications_circonstances.md`
- `knowledge/05_theorie_peau_obstetrique.md`
- `knowledge/06_theorie_traumatologie_secours_routier.md`
- `knowledge/07_theorie_immobilisation_hygiene_smv.md`
- `knowledge/08_theorie_pediatrie_geriatrie.md`
- `knowledge/09_ft_relationnel.md`
- `knowledge/10_ft_hygiene.md`
- `knowledge/11_ft_gestes_urgence.md`
- `knowledge/12_ft_mesures_bilans.md`
- `knowledge/13_ft_relevage_transport.md`
- `knowledge/14_ft_immobilisation_extraction.md`

## Réglages recommandés

- `Modèle recommandé` : pas de recommandation
- `Recherche sur le Web` : désactivé
- `Canevas` : désactivé
- `Génération d'images` : désactivé
- `Interpréteur de code & analyse de données` : désactivé
- `Actions` : aucune

## Contrôle final

Teste avec :

1. `Quels sont les signes d'AVC selon le corpus ?`
2. `Quelle est la conduite à tenir en cas d'AVC selon le corpus ?`
3. `Que dit le corpus sur la prise en charge d'une parturiente ?`
4. `Que dit le corpus du score de Malinas ?`

Résultat attendu pour la question 4 avec un pack strict :

`Je ne trouve pas cette information dans le corpus SDIS 31 chargé.`

## Limite volontaire du pack strict

Si un terme n'existe pas textuellement dans le corpus chargé, le GPT doit le dire.

Exemple :

- `score de Malinas` n'apparaît pas dans le corpus extrait ;
- le pack v2 améliore la recherche des notions présentes ;
- il ne peut pas inventer un pont terminologique externe sans sortir du corpus strict.
