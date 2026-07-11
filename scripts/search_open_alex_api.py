#!/usr/bin/env python3
"""
OpenAlex Search - Scoping Review
Accessible Science Communication for Deaf People

Busca via API do OpenAlex (urllib, sem dependências) e exporta CSV + RIS
com o máximo de metadados úteis para comparação no Rayyan.
"""

from __future__ import annotations

import csv
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

# ─── CONFIGURAÇÃO ────────────────────────────────────────────────────────────

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
DIR = ROOT / "data" / "raw" / "open_alex"
READY = ROOT / "data" / "normalized"


def _load_dotenv(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")

EMAIL = os.environ.get("OPENALEX_EMAIL", "research@ciatec.local")
MAX_RESULTS = int(os.environ.get("OPENALEX_MAX_RESULTS", "2000"))
OUTPUT_CSV = DIR / "openalex_results.csv"
OUTPUT_RIS = READY / "open_alex.ris"
OUTPUT_JSON = DIR / "openalex_results.json"
OUTPUT_LOG = DIR / "openalex_search_report.log"

BASE_URL = "https://api.openalex.org/works"

# ─── QUERY (booleana nativa do OpenAlex) ─────────────────────────────────────

POPULATION = (
    'deaf OR "sign language" OR "deaf community" OR "deaf culture" '
    'OR "hard of hearing"'
)

CONCEPT = (
    '"science communication" OR "scientific communication" '
    'OR "science dissemination" OR "scientific information" '
    'OR "access to information" OR "public engagement with science" '
    'OR "scientific literacy"'
)

SEARCH_QUERY = f"({POPULATION}) AND ({CONCEPT})"

# Campos amplos para triagem / deduplicação no Rayyan
SELECT_FIELDS = ",".join(
    [
        "id",
        "doi",
        "ids",
        "title",
        "display_name",
        "publication_year",
        "publication_date",
        "type",
        "language",
        "authorships",
        "primary_location",
        "best_oa_location",
        "biblio",
        "abstract_inverted_index",
        "concepts",
        "keywords",
        "topics",
        "open_access",
        "cited_by_count",
        "locations_count",
        "referenced_works_count",
        "related_works",
    ]
)

TYPE_TO_TY = {
    "article": "JOUR",
    "review": "JOUR",
    "preprint": "JOUR",
    "book": "BOOK",
    "book-chapter": "CHAP",
    "dissertation": "THES",
    "editorial": "JOUR",
    "letter": "JOUR",
    "peer-review": "JOUR",
    "report": "RPRT",
    "standard": "STD",
    "dataset": "DATA",
    "other": "GEN",
}


def ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Logger:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.lines: list[str] = []

    def log(self, msg: str) -> None:
        line = f"[{ts()}] {msg}"
        self.lines.append(line)
        print(line)

    def flush(self) -> None:
        self.path.write_text("\n".join(self.lines) + "\n", encoding="utf-8")


def api_get(params: dict) -> dict:
    query = urllib.parse.urlencode(params, safe=",:")
    url = f"{BASE_URL}?{query}"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"ScopeReview/1.0 (mailto:{EMAIL})",
            "Accept": "application/json",
        },
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


def search_openalex(query: str, per_page: int = 200, max_results: int = 2000) -> tuple[list, int]:
    results: list = []
    cursor = "*"
    total_count = 0

    while len(results) < max_results:
        params = {
            "search": query,
            "per-page": min(per_page, max_results - len(results)),
            "cursor": cursor,
            "select": SELECT_FIELDS,
        }
        try:
            data = api_get(params)
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")[:500]
            raise RuntimeError(f"HTTP {e.code}: {body}") from e
        except Exception as e:
            raise RuntimeError(f"Falha na requisição: {e}") from e

        meta = data.get("meta") or {}
        if not total_count:
            total_count = int(meta.get("count") or 0)

        items = data.get("results") or []
        if not items:
            break

        results.extend(items)
        print(f"  [{ts()}] Coletados: {len(results)} / {max_results}")
        cursor = meta.get("next_cursor")
        if not cursor:
            break
        time.sleep(0.2)

    return results[:max_results], total_count


def reconstruct_abstract(inverted_index: dict | None) -> str:
    if not inverted_index:
        return ""
    word_positions: list[tuple[int, str]] = []
    for word, positions in inverted_index.items():
        for pos in positions:
            word_positions.append((pos, word))
    word_positions.sort()
    return " ".join(word for _, word in word_positions)


def extract_authors(authorships: list) -> list[str]:
    authors: list[str] = []
    for a in authorships or []:
        name = (a.get("author") or {}).get("display_name") or ""
        if name:
            authors.append(name)
    return authors


def extract_affiliations(authorships: list) -> list[str]:
    seen: set[str] = set()
    out: list[str] = []
    for a in authorships or []:
        for inst in a.get("institutions") or []:
            name = inst.get("display_name") or ""
            if name and name not in seen:
                seen.add(name)
                out.append(name)
    return out


def extract_journal(primary_location: dict | None) -> str:
    if not primary_location:
        return ""
    source = primary_location.get("source") or {}
    return source.get("display_name") or ""


def extract_issn(primary_location: dict | None) -> str:
    if not primary_location:
        return ""
    source = primary_location.get("source") or {}
    issn_l = source.get("issn_l") or ""
    if issn_l:
        return issn_l
    issns = source.get("issn") or []
    return issns[0] if issns else ""


def extract_keywords(rec: dict) -> list[str]:
    kws: list[str] = []
    seen: set[str] = set()

    def add(term: str) -> None:
        t = (term or "").strip()
        if not t:
            return
        key = t.lower()
        if key not in seen:
            seen.add(key)
            kws.append(t)

    for kw in rec.get("keywords") or []:
        add(kw.get("display_name") or "")

    for concept in rec.get("concepts") or []:
        score = concept.get("score")
        if score is None or score >= 0.3:
            add(concept.get("display_name") or "")

    for topic in rec.get("topics") or []:
        add(topic.get("display_name") or "")
        field = topic.get("field") or {}
        add(field.get("display_name") or "")

    return kws


def normalize_doi(doi: str | None) -> str:
    if not doi:
        return ""
    doi = doi.strip()
    for prefix in ("https://doi.org/", "http://doi.org/"):
        if doi.lower().startswith(prefix):
            return doi[len(prefix) :]
    return doi


def extract_ids(rec: dict) -> dict[str, str]:
    ids = rec.get("ids") or {}
    out = {
        "openalex": rec.get("id") or ids.get("openalex") or "",
        "doi": normalize_doi(rec.get("doi") or ids.get("doi")),
        "pmid": "",
        "pmcid": "",
        "mag": str(ids.get("mag") or ""),
    }
    pmid = ids.get("pmid") or ""
    if pmid:
        out["pmid"] = str(pmid).replace("https://pubmed.ncbi.nlm.nih.gov/", "").strip("/")
    pmcid = ids.get("pmcid") or ""
    if pmcid:
        out["pmcid"] = str(pmcid).replace("https://www.ncbi.nlm.nih.gov/pmc/articles/", "").strip("/")
    return out


def to_ris(records: list) -> str:
    blocks: list[str] = []
    for r in records:
        wtype = (r.get("type") or "article").lower()
        lines: list[str] = [f"TY  - {TYPE_TO_TY.get(wtype, 'JOUR')}"]

        for au in extract_authors(r.get("authorships") or []):
            lines.append(f"AU  - {au}")

        title = r.get("title") or r.get("display_name") or ""
        if title:
            lines.append(f"TI  - {title}")

        loc = r.get("primary_location") or {}
        journal = extract_journal(loc)
        if journal:
            lines.append(f"T2  - {journal}")
            lines.append(f"JO  - {journal}")

        abstract = reconstruct_abstract(r.get("abstract_inverted_index"))
        if abstract:
            lines.append(f"AB  - {abstract}")

        for kw in extract_keywords(r):
            lines.append(f"KW  - {kw}")

        year = r.get("publication_year")
        if year:
            lines.append(f"PY  - {year}")
            lines.append(f"Y1  - {year}")

        pub_date = r.get("publication_date") or ""
        if pub_date:
            lines.append(f"DA  - {pub_date}")

        biblio = r.get("biblio") or {}
        if biblio.get("volume"):
            lines.append(f"VL  - {biblio['volume']}")
        if biblio.get("issue"):
            lines.append(f"IS  - {biblio['issue']}")
        if biblio.get("first_page"):
            lines.append(f"SP  - {biblio['first_page']}")
        if biblio.get("last_page"):
            lines.append(f"EP  - {biblio['last_page']}")

        ids = extract_ids(r)
        if ids["doi"]:
            lines.append(f"DO  - {ids['doi']}")
        issn = extract_issn(loc)
        if issn:
            lines.append(f"SN  - {issn}")

        lang = r.get("language") or ""
        if lang:
            lines.append(f"LA  - {lang}")

        url = loc.get("landing_page_url") or ""
        if not url:
            oa_loc = r.get("best_oa_location") or {}
            url = oa_loc.get("landing_page_url") or oa_loc.get("pdf_url") or ""
        if url:
            lines.append(f"UR  - {url}")
        if ids["doi"]:
            lines.append(f"UR  - https://doi.org/{ids['doi']}")

        if ids["openalex"]:
            lines.append(f"AN  - {ids['openalex']}")
        if ids["pmid"]:
            lines.append(f"AN  - PMID:{ids['pmid']}")
        if ids["pmcid"]:
            lines.append(f"AN  - {ids['pmcid']}")

        for aff in extract_affiliations(r.get("authorships") or [])[:15]:
            lines.append(f"AD  - {aff}")

        if wtype:
            lines.append(f"M3  - {wtype}")

        oa = r.get("open_access") or {}
        notes = []
        if oa.get("is_oa") is not None:
            notes.append(f"OA={oa.get('is_oa')}")
        if oa.get("oa_status"):
            notes.append(f"oa_status={oa.get('oa_status')}")
        if r.get("cited_by_count") is not None:
            notes.append(f"cited_by={r.get('cited_by_count')}")
        if notes:
            lines.append(f"N1  - {'; '.join(notes)}")

        db = "OpenAlex"
        lines.append(f"DB  - {db}")
        lines.append("ER  - ")
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def save_csv(records: list, filename: Path) -> None:
    fieldnames = [
        "Title",
        "Authors",
        "Year",
        "PublicationDate",
        "Journal",
        "ISSN",
        "Volume",
        "Issue",
        "StartPage",
        "EndPage",
        "DOI",
        "PMID",
        "PMCID",
        "Abstract",
        "Keywords",
        "Language",
        "Type",
        "CitedBy",
        "OpenAccess",
        "OAStatus",
        "Affiliations",
        "OpenAlexID",
        "URL",
        "PDFURL",
    ]
    with filename.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            biblio = r.get("biblio") or {}
            loc = r.get("primary_location") or {}
            oa = r.get("open_access") or {}
            oa_loc = r.get("best_oa_location") or {}
            ids = extract_ids(r)
            writer.writerow(
                {
                    "Title": r.get("title") or r.get("display_name") or "",
                    "Authors": "; ".join(extract_authors(r.get("authorships") or [])),
                    "Year": r.get("publication_year") or "",
                    "PublicationDate": r.get("publication_date") or "",
                    "Journal": extract_journal(loc),
                    "ISSN": extract_issn(loc),
                    "Volume": biblio.get("volume") or "",
                    "Issue": biblio.get("issue") or "",
                    "StartPage": biblio.get("first_page") or "",
                    "EndPage": biblio.get("last_page") or "",
                    "DOI": ids["doi"],
                    "PMID": ids["pmid"],
                    "PMCID": ids["pmcid"],
                    "Abstract": reconstruct_abstract(r.get("abstract_inverted_index")),
                    "Keywords": "; ".join(extract_keywords(r)),
                    "Language": r.get("language") or "",
                    "Type": r.get("type") or "",
                    "CitedBy": r.get("cited_by_count") or 0,
                    "OpenAccess": oa.get("is_oa") or False,
                    "OAStatus": oa.get("oa_status") or "",
                    "Affiliations": "; ".join(extract_affiliations(r.get("authorships") or [])),
                    "OpenAlexID": ids["openalex"],
                    "URL": loc.get("landing_page_url") or "",
                    "PDFURL": oa_loc.get("pdf_url") or loc.get("pdf_url") or "",
                }
            )


def coverage_stats(records: list, logger: Logger) -> None:
    n = len(records) or 1
    has_ab = sum(1 for r in records if r.get("abstract_inverted_index"))
    has_doi = sum(1 for r in records if extract_ids(r)["doi"])
    has_pmid = sum(1 for r in records if extract_ids(r)["pmid"])
    has_kw = sum(1 for r in records if extract_keywords(r))
    has_au = sum(1 for r in records if extract_authors(r.get("authorships") or []))
    logger.log("--- Cobertura de campos ---")
    logger.log(f"Com abstract: {has_ab}/{len(records)} ({100*has_ab/n:.1f}%)")
    logger.log(f"Com DOI: {has_doi}/{len(records)} ({100*has_doi/n:.1f}%)")
    logger.log(f"Com PMID: {has_pmid}/{len(records)} ({100*has_pmid/n:.1f}%)")
    logger.log(f"Com keywords/concepts: {has_kw}/{len(records)} ({100*has_kw/n:.1f}%)")
    logger.log(f"Com autores: {has_au}/{len(records)} ({100*has_au/n:.1f}%)")


def main() -> None:
    logger = Logger(OUTPUT_LOG)
    logger.log("Início da busca OpenAlex (metadados amplos)")
    logger.log(f"Pasta: {DIR}")
    logger.log(f"Query: {SEARCH_QUERY}")
    logger.log(f"MAX_RESULTS: {MAX_RESULTS}")
    logger.log(f"Campos select: {SELECT_FIELDS}")

    try:
        records, total_count = search_openalex(
            SEARCH_QUERY, per_page=200, max_results=MAX_RESULTS
        )
    except Exception as e:
        logger.log(f"ERRO: {e}")
        logger.flush()
        raise SystemExit(1)

    logger.log(f"Total reportado pela API (meta.count): {total_count}")
    logger.log(f"Registros coletados: {len(records)}")
    if total_count > len(records):
        logger.log(
            f"Nota: API tem {total_count} hits; exportando os {len(records)} primeiros (relevância OpenAlex)."
        )

    coverage_stats(records, logger)

    save_csv(records, OUTPUT_CSV)
    OUTPUT_RIS.write_text(to_ris(records), encoding="utf-8")
    OUTPUT_JSON.write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    ris_mb = OUTPUT_RIS.stat().st_size / (1024 * 1024)
    json_mb = OUTPUT_JSON.stat().st_size / (1024 * 1024)

    logger.log("--- Saídas ---")
    logger.log(f"CSV: {OUTPUT_CSV.name}")
    logger.log(f"RIS: {OUTPUT_RIS.name} ({ris_mb:.2f} MB)  ← preferir no Rayyan")
    logger.log(f"JSON: {OUTPUT_JSON.name} ({json_mb:.2f} MB)  ← backup completo da API")
    logger.log(f"Registros exportados: {len(records)}")
    logger.log("Fim da busca")
    logger.flush()
    print(f"Log salvo em: {OUTPUT_LOG}")


if __name__ == "__main__":
    main()
