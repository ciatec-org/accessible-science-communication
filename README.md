# Accessible Science Communication for Deaf People and Sign Language Users

**Search data repository** for a JBI-informed **scoping review** mapping accessible science communication initiatives for Deaf people and sign language users.

| Resource | Role | Link / ID |
|---|---|---|
| **Protocol (narrative)** | Objectives, PCC, methods, eligibility | [OSF project](https://osf.io/XXXX) <!-- replace XXXX --> |
| **Protocol registration** | Time-stamped protocol record | [OSF Registries](https://osf.io/XXXX) <!-- or PROSPERO ID: CRDXXXXXXXX if registered --> |
| **Archived dataset** | Versioned search exports + DOI | [Zenodo](https://doi.org/10.5281/zenodo.XXXX) <!-- replace DOI --> |
| **Screening** | Title/abstract screening | [Rayyan](https://rayyan.ai/reviews/XXXX) <!-- replace review URL --> |
| **This repository** | Living queries, raw/normalised exports, conversion scripts | — |

> Screening outcomes, inclusion decisions, and the final evidence map are maintained on OSF / in the review manuscript—not in this repository alone.

## About this repository

This repository supports **transparency and reproducibility of the literature search**. It contains:

- executed search strategies (`queries/`);
- original database exports (`data/raw/`);
- Rayyan-ready RIS/NBIB files (`data/normalized/`);
- conversion and API scripts (`scripts/`);
- a search inventory with record counts (`logs/search_inventory.md`).

It does **not** replace the protocol, the full methods narrative, or the synthesised results.

## Review overview

**Objective.** To map and synthesise evidence on accessible science communication for Deaf people and sign language users, describing initiatives, strategies, resources, technologies, contexts, barriers, facilitators, and knowledge gaps.

**Review question.** How has the scientific literature described accessible science communication initiatives for Deaf people and sign language users?

**Sub-questions**

- What types of accessible science communication initiatives have been reported?
- What strategies, resources, and technologies have been used?
- In which contexts have these initiatives been implemented?
- What barriers and facilitators have been reported?
- What knowledge gaps remain in the literature?

**PCC framework**

| Element | Scope |
|---|---|
| **Population** | Deaf people, Deaf communities, and sign language users |
| **Concept** | Accessible science communication (translation, interpretation, adaptation, accessible resources, assistive technologies) |
| **Context** | Any setting (education, healthcare, museums, science centres, universities, digital/online media) |

Methods follow **JBI** guidance for scoping reviews. Search strategies were developed first in PubMed (MeSH + free text) and adapted to each database’s vocabulary and syntax to support transparency and reproducibility.

## Search coverage

Searches were executed on **1 July 2026** (strategy / PubMed reference run) and **10 July 2026** (multi-database exports and API retrieval).

Sources include PubMed, Web of Science, Scopus, Embase, SciELO, LILACS/BVS, PsycINFO, ERIC, CINAHL, LISTA, SocINDEX, Google Scholar, and OpenAlex.

See [`logs/search_inventory.md`](logs/search_inventory.md) for per-database dates, tools, and normalised record counts  
(**73 884** records summed across normalised files, before cross-database deduplication).

Protocol hit counts and export counts may differ slightly (e.g. PubMed protocol count **6 048** vs normalised export **6 080**); the inventory documents these differences.

## Repository layout

| Path | Role |
|---|---|
| `queries/` | Search strategies as executed (one file per database) |
| `data/raw/` | Original exports per database |
| `data/normalized/` | Rayyan-compatible RIS/NBIB (one file per source) |
| `scripts/` | Search and format-conversion utilities |
| `logs/` | Search inventory and operational notes |

## Reproducing the pipeline

```bash
cp .env.example .env   # add API emails/keys as needed
```

| Script | Purpose |
|---|---|
| `scripts/search_open_alex_api.py` | OpenAlex API → RIS/CSV/JSON |
| `scripts/embase_xml_to_ris.py` | Embase XML → RIS |
| `scripts/eric_merge_nbib.py` | Merge ERIC NBIB → RIS |
| `scripts/psycnet_merge_ris.py` | Merge cleaned PsycNET RIS |
| `scripts/wos_to_ris.py` | Web of Science TXT → RIS |
| `scripts/organize_for_rayyan.py` | Legacy one-shot organiser (already applied) |

`.env` is gitignored. Do not commit credentials.

## How to cite

When citing the **search dataset**, prefer the Zenodo DOI (stable, versioned):

> [Authors]. ([Year]). *Accessible science communication for Deaf people and sign language users: scoping review search data* (Version X) [Data set]. Zenodo. https://doi.org/10.5281/zenodo.XXXX

When citing the **protocol**, use the OSF / registry record:

> [Authors]. ([Year]). *Accessible science communication for Deaf people and sign language users: a scoping review protocol*. OSF. https://osf.io/XXXX

<!-- Optional PROSPERO line (only if registered):
> [Authors]. ([Year]). Accessible science communication for Deaf people and sign language users: a scoping review. PROSPERO CRDXXXXXXXX.
-->

## Licence

<!-- e.g. CC BY 4.0 — confirm before publication -->
**Licence:** [TO BE CONFIRMED — e.g. CC BY 4.0]

Users remain responsible for complying with each database’s redistribution terms when reusing raw bibliographic exports.

## Contact

**Corresponding author / team:** [name@institution.edu]  
**Project page:** [https://osf.io/XXXX]
