#!/usr/bin/env python3
"""Merge ERIC exports (.nbib) and produce Rayyan-ready RIS.

ERIC .nbib is not PubMed/MEDLINE (no PMID-); Rayyan expects RIS.
Outputs:
  - data/raw/eric/eric_all.nbib  (merged intermediate file)
  - data/normalized/eric.ris     (Rayyan import)
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
DIR = ROOT / "data" / "raw" / "eric"
READY = ROOT / "data" / "normalized"
OUT_NBIB = DIR / "eric_all.nbib"
OUT_RIS = READY / "eric.ris"
OUT_LOG = DIR / "eric_merge_report.log"

SKIP_NBIB = {OUT_NBIB.name}

# Rayyan rejeita RPRT/GEN (e tipos similares) — usar só tipos amplamente aceitos.
PT_TO_TY = (
    ("Journal Articles", "JOUR"),
    ("Books", "BOOK"),
    ("Dissertations/Theses", "THES"),
    ("Speeches/Meeting Papers", "CONF"),
    ("Collected Works - Proceedings", "CONF"),
    ("Collected Works", "BOOK"),
    ("Guides", "JOUR"),
    ("Tests/Questionnaires", "JOUR"),
    ("Information Analyses", "JOUR"),
    ("Opinion Papers", "JOUR"),
    ("Reports", "JOUR"),  # era RPRT; Rayyan não aceita
    ("ERIC Publications", "JOUR"),  # era GEN
    ("Reference Materials", "JOUR"),  # era GEN
)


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


def split_nbib_records(text: str) -> list[str]:
    """Split ERIC .nbib into records (each starts with OWN -)."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    records: list[list[str]] = []
    current: list[str] = []

    for line in lines:
        if line.startswith("OWN -") or line.startswith("OWN-"):
            if current and any(l.strip() for l in current):
                records.append(current)
            current = [line]
        else:
            current.append(line)

    if current and any(l.strip() for l in current):
        records.append(current)

    out: list[str] = []
    for rec in records:
        while rec and not rec[-1].strip():
            rec.pop()
        out.append("\n".join(rec).strip() + "\n")
    return out


def field_values(record: str, tag: str) -> list[str]:
    prefix = f"{tag} -"
    prefix2 = f"{tag}-"
    vals: list[str] = []
    for line in record.splitlines():
        if line.startswith(prefix):
            vals.append(line[len(prefix) :].strip())
        elif line.startswith(prefix2):
            vals.append(line[len(prefix2) :].strip())
    return vals


def dedup_key(record: str) -> tuple[str, str] | None:
    oids = field_values(record, "OID")
    if oids:
        return ("OID", oids[0].upper())
    aids = field_values(record, "AID")
    for aid in aids:
        aid_l = aid.lower()
        if "10." in aid_l:
            idx = aid_l.find("10.")
            doi = aid[idx:].split()[0].rstrip(".)")
            return ("DOI", doi.lower())
    tis = field_values(record, "TI")
    dps = field_values(record, "DP")
    if tis:
        return ("TI_DP", f"{tis[0].lower().strip()}|{dps[0] if dps else ''}")
    return None


def parse_fields(record: str) -> list[tuple[str, str]]:
    fields: list[tuple[str, str]] = []
    tag_re = re.compile(r"^([A-Z]{1,4})\s*-\s?(.*)$")
    for line in record.splitlines():
        if not line.strip():
            continue
        if line.startswith("      ") and fields:
            tag, prev = fields[-1]
            fields[-1] = (tag, f"{prev} {line.strip()}")
            continue
        m = tag_re.match(line)
        if not m:
            continue
        fields.append((m.group(1), m.group(2).strip()))
    return fields


def infer_ty(pts: list[str]) -> str:
    for pt in pts:
        for prefix, ty in PT_TO_TY:
            if pt.startswith(prefix) or pt == prefix:
                return ty
    return "JOUR"  # fallback Rayyan-safe (não usar GEN/RPRT)


def year_from_dp(dp: str) -> str:
    m = re.search(r"(19|20)\d{2}", dp)
    return m.group(0) if m else ""


def pages_to_sp_ep(pg: str) -> tuple[str, str]:
    pg = pg.strip()
    if not pg:
        return "", ""
    m = re.match(r"^(\d+)\s*-\s*(\d+)$", pg)
    if m:
        return m.group(1), m.group(2)
    return pg, ""


def doi_from_aid(aid: str) -> str | None:
    aid_l = aid.lower()
    if "10." in aid_l:
        idx = aid_l.find("10.")
        doi = aid[idx:].split()[0].rstrip(".)],")
        if doi.startswith("10."):
            return doi
    return None


def record_to_ris(record: str) -> str:
    fields = parse_fields(record)
    by_tag: dict[str, list[str]] = {}
    for tag, val in fields:
        by_tag.setdefault(tag, []).append(val)

    lines: list[str] = [f"TY  - {infer_ty(by_tag.get('PT', []))}"]

    for au in by_tag.get("AU", []):
        if au:
            lines.append(f"AU  - {au}")
    for ti in by_tag.get("TI", []):
        lines.append(f"TI  - {ti}")
    for jt in by_tag.get("JT", []):
        lines.append(f"T2  - {jt}")
        lines.append(f"JO  - {jt}")
    for ab in by_tag.get("AB", []):
        lines.append(f"AB  - {ab}")
    for ot in by_tag.get("OT", []):
        lines.append(f"KW  - {ot}")
    for dp in by_tag.get("DP", []):
        year = year_from_dp(dp)
        if year:
            lines.append(f"PY  - {year}")
            lines.append(f"Y1  - {year}")
        lines.append(f"DA  - {dp}")
    for vi in by_tag.get("VI", []):
        lines.append(f"VL  - {vi}")
    for ip in by_tag.get("IP", []):
        lines.append(f"IS  - {ip}")
    for pg in by_tag.get("PG", []):
        sp, ep = pages_to_sp_ep(pg)
        if sp:
            lines.append(f"SP  - {sp}")
        if ep:
            lines.append(f"EP  - {ep}")

    dois: list[str] = []
    urls: list[str] = []
    for aid in by_tag.get("AID", []):
        doi = doi_from_aid(aid)
        if doi:
            dois.append(doi)
        elif aid.startswith("http"):
            urls.append(aid)
    for doi in dict.fromkeys(dois):
        lines.append(f"DO  - {doi}")
    for lid in by_tag.get("LID", []):
        if lid.startswith("http"):
            urls.append(lid)
    for url in dict.fromkeys(urls):
        lines.append(f"UR  - {url}")

    for issn in by_tag.get("ISSN", []):
        sn = re.sub(r"^(E?ISSN)-", "", issn, flags=re.I).strip()
        if sn:
            lines.append(f"SN  - {sn}")
    for isbn in by_tag.get("ISBN", []):
        lines.append(f"SN  - {isbn}")
    for la in by_tag.get("LA", []):
        lines.append(f"LA  - {la}")
    for oid in by_tag.get("OID", []):
        lines.append(f"ID  - {oid}")
        lines.append(f"AN  - ERIC:{oid}")

    lines.append("DB  - ERIC")
    lines.append("ER  -")
    return "\n".join(lines)


def main() -> None:
    logger = Logger(OUT_LOG)
    logger.log("Starting ERIC → RIS merge")
    logger.log(f"Folder: {DIR}")
    READY.mkdir(parents=True, exist_ok=True)

    files = sorted(p for p in DIR.glob("*.nbib") if p.name not in SKIP_NBIB)
    if not files:
        logger.log("ERROR: no .nbib files found.")
        logger.flush()
        raise SystemExit(1)

    logger.log(f".nbib files found: {len(files)}")

    all_recs: list[tuple[str, str]] = []
    per_file: list[tuple[str, int]] = []

    for path in files:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        recs = split_nbib_records(text)
        per_file.append((path.name, len(recs)))
        logger.log(f"Read: {path.name} -> {len(recs)} records")
        for rec in recs:
            all_recs.append((path.name, rec))

    total = len(all_recs)
    logger.log(f"Total read: {total}")

    seen: set[str] = set()
    unique: list[str] = []
    dup_oid = dup_doi = dup_ti = no_key = 0

    for source, rec in all_recs:
        key = dedup_key(rec)
        if key is None:
            no_key += 1
            unique.append(rec)
            ti = (field_values(rec, "TI") or [""])[0][:80]
            logger.log(f"WARNING: no OID/DOI/TI — kept (source={source}, TI={ti})")
            continue
        kind, value = key
        composite = f"{kind}:{value}"
        if composite in seen:
            if kind == "OID":
                dup_oid += 1
            elif kind == "DOI":
                dup_doi += 1
            else:
                dup_ti += 1
            continue
        seen.add(composite)
        unique.append(rec)

    removed = dup_oid + dup_doi + dup_ti
    logger.log("--- Deduplication summary ---")
    logger.log(f"Unique kept: {len(unique)}")
    logger.log(
        f"Duplicates removed: {removed} (OID={dup_oid}, DOI={dup_doi}, TI+DP={dup_ti})"
    )
    logger.log(f"No key (kept): {no_key}")

    OUT_NBIB.write_text("\n".join(unique) + "\n", encoding="utf-8")
    ris_blocks = [record_to_ris(r) for r in unique]
    OUT_RIS.write_text("\n\n".join(ris_blocks) + "\n", encoding="utf-8", newline="\r\n")

    # remove legacy NBIB under normalized/, if present
    legacy = READY / "eric.nbib"
    if legacy.is_file():
        legacy.unlink()
        logger.log(f"Removed legacy file: {legacy}")

    logger.log("--- Outputs ---")
    logger.log(
        f"Intermediate NBIB: {OUT_NBIB.relative_to(ROOT)} "
        f"({OUT_NBIB.stat().st_size / (1024 * 1024):.2f} MB)"
    )
    logger.log(
        f"Rayyan RIS: {OUT_RIS.relative_to(ROOT)} "
        f"({OUT_RIS.stat().st_size / (1024 * 1024):.2f} MB, {len(ris_blocks)} records)"
    )
    logger.log("Files processed:")
    for name, count in per_file:
        logger.log(f"  - {name}: {count}")
    logger.log("Merge finished")
    logger.flush()
    print(f"Log saved to: {OUT_LOG}")


if __name__ == "__main__":
    main()
