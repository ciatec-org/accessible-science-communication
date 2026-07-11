# Search Inventory
# Counts = records in `data/normalized/` (Rayyan-ready exports).
# Detailed conversion logs remain under `data/raw/<database>/`.

| Database | Date | Records (normalized) | Tool / Interface | Notes |
|---|---|---|---|---|
| PubMed | 2026-07-01 | 6080 | PubMed Advanced Search | Protocol hit count 6048; export `.nbib` has 6080 |
| Web of Science | 2026-07-10 | 7412 | WoS export + `wos_to_ris.py` | 15 TXT batches merged |
| Scopus | 2026-07-10 | 13256 | Scopus export | RIS |
| Embase | 2026-07-10 | 8979 | Embase XML + `embase_xml_to_ris.py` | 1 XML → RIS |
| SciELO | 2026-07-10 | 351 | SciELO.org | EN/PT/ES free-text |
| LILACS | 2026-07-10 | 1480 | BVS / LILACS | DeCS + free-text |
| BVS (complementary) | 2026-07-10 | 15398 | BVS iAH | Broader portal export; overlaps other sources |
| PsycINFO | 2026-07-10 | 6293 | PsycNET / EBSCOhost | Multiple RIS batches |
| ERIC | 2026-07-10 | 4000 | ERIC NBIB + `eric_merge_nbib.py` | 4200 read → 4000 unique |
| CINAHL | 2026-07-10 | 8355 | EBSCOhost | RIS |
| LISTA | 2026-07-10 | 23 | EBSCOhost | Free-text |
| SocINDEX | 2026-07-10 | 57 | EBSCOhost | Free-text |
| Google Scholar | 2026-07-10 | 100 | Publish or Perish 8.19 | Cap due to traffic limits |
| OpenAlex | 2026-07-10 | 2000 | API + `search_open_alex_api.py` | meta.count 12374; top-2000 by relevance |

**Total (sum of normalized files, before cross-database deduplication):** 73884

Queries: `queries/<database>.txt`  
Raw exports: `data/raw/<database>/`  
Rayyan-ready: `data/normalized/`  
Scripts: `scripts/`
