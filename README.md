# Accessible Science Communication for Deaf People — Search Data

Scoping review **search data** repository (queries, raw exports, Rayyan-ready files, scripts, inventory).

Protocol, methods narrative, screening outcomes, and consolidated results live on **OSF / Zenodo**. Title/abstract screening runs on **Rayyan**.

- Protocol / docs: _[OSF link]_
- Screening: _[Rayyan link]_
- Archived dataset: _[Zenodo DOI]_

## Contents

| Path | Role |
|---|---|
| `queries/` | Search strategies by database |
| `data/raw/` | Original exports per database |
| `data/normalized/` | Rayyan-compatible RIS/NBIB (one file per source) |
| `scripts/` | Search and conversion scripts |
| `logs/` | Search inventory |

Searches conducted: **2026-07-01** (strategy date) and **2026-07-10** (exports / API).

## Setup

```bash
cp .env.example .env   # fill API keys / emails if needed
```

`.env` is gitignored. Do not commit secrets.

## Scripts

| Script | Purpose |
|---|---|
| `scripts/search_open_alex_api.py` | OpenAlex API search → RIS/CSV/JSON |
| `scripts/embase_xml_to_ris.py` | Embase XML → RIS |
| `scripts/eric_merge_nbib.py` | Merge ERIC NBIB batches |
| `scripts/wos_to_ris.py` | Web of Science TXT → RIS |
| `scripts/organize_for_rayyan.py` | Legacy one-shot organizer (already applied) |
