#!/usr/bin/env python3
"""Merge ERIC exports (.nbib) and produce Rayyan-ready RIS.

ERIC .nbib is not PubMed/MEDLINE (no PMID-); Rayyan expects RIS.
Outputs:
  - data/raw/eric/eric_all.nbib  (merged intermediate file)
  - data/normalized/eric.ris     (Rayyan import)

The RIS output mirrors the structure of data/normalized/psycnet.ris, which
imports cleanly: same tag vocabulary, same tag order, one value per tag
(except AU/KW), CRLF line endings, no BOM, blank line between records.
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

# psycnet.ris usa somente JOUR/THES/CHAP/BOOK — manter o mesmo conjunto fechado.
ALLOWED_TY = ("JOUR", "THES", "CHAP", "BOOK")

PT_TO_TY = (
    ("Journal Articles", "JOUR"),
    ("Dissertations/Theses", "THES"),
    ("Books", "BOOK"),
    ("Collected Works", "BOOK"),
    ("Speeches/Meeting Papers", "JOUR"),
    ("Guides", "JOUR"),
    ("Tests/Questionnaires", "JOUR"),
    ("Information Analyses", "JOUR"),
    ("Opinion Papers", "JOUR"),
    ("Reports", "JOUR"),
    ("ERIC Publications", "JOUR"),
    ("Reference Materials", "JOUR"),
)

ROLE_SUFFIX_RE = re.compile(
    r",\s*(?:Ed|Eds|Editor|Editors|Comp|Comps|Compiler|Compilers"
    r"|Trans|Translator|Translators)\.?\s*$",
    re.I,
)

# Tokens that mark a corporate author: never invert these into "Surname, Given".
ORG_HINTS = frozenset(
    """
    academy administration agency alliance assn assoc associates association
    authority board bureau center centre chapter clearinghouse coll college
    commission committee company conference congress consortium coop
    cooperative corp corporation council department dept division educational
    federation forum foundation government group inc institute institution
    international laboratory league llc ltd ministry museum national network
    office organisation organization panel partnership press program programme
    project publications publishers publishing region research school
    secretariat service services society state symposium system task trust
    union univ university workshop
    """.split()
)

NAME_PARTICLES = frozenset(
    "al bin da das de del della den der di do dos du el ibn la le mac mc "
    "san santa st st. ter van von y zu".split()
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
    """Lê um campo do .nbib. O ERIC alinha as tags ("TI  - " x "OID - "),
    portanto o número de espaços antes do hífen é variável."""
    pattern = re.compile(rf"^{re.escape(tag)}\s*-\s?(.*)$")
    vals: list[str] = []
    for line in record.splitlines():
        m = pattern.match(line)
        if m:
            vals.append(m.group(1).strip())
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
    for prefix, ty in PT_TO_TY:
        for pt in pts:
            if pt.startswith(prefix):
                return ty
    return "JOUR"  # fallback Rayyan-safe; nunca retornar GEN/RPRT/CONF


def year_from_dp(dp: str) -> str:
    m = re.search(r"(19|20)\d{2}", dp)
    return m.group(0) if m else ""


def pages_to_sp_ep(pg: str) -> tuple[str, str]:
    """psycnet.ris nunca traz SP sem EP: página única vira SP == EP."""
    pg = pg.strip()
    if not pg:
        return "", ""
    m = re.match(r"^(\d+)\s*-\s*(\d+)$", pg)
    if m:
        return m.group(1), m.group(2)
    return pg, pg


def is_corporate(name: str) -> bool:
    tokens = [t.strip(".,()").lower() for t in name.replace(",", " ").split()]
    if any(t in ORG_HINTS for t in tokens):
        return True
    words = name.split()
    if len(words) > 5:
        return True
    # "Association for ... Deaf People." — corporativos vêm com ponto final,
    # nomes pessoais só terminam em ponto quando a última parte é inicial.
    return name.endswith(".") and len(words[-1].rstrip(".")) > 2


def normalize_author(raw: str) -> str:
    """Devolve "Sobrenome, Nome" com no máximo uma vírgula, como em psycnet.ris."""
    name = " ".join(raw.split()).strip(" ;")
    while True:
        stripped = ROLE_SUFFIX_RE.sub("", name).strip()
        if stripped == name:
            break
        name = stripped
    name = name.rstrip(",").strip()
    if not name:
        return ""

    if "," in name:
        head, *rest = [p.strip() for p in name.split(",")]
        tail = " ".join(p for p in rest if p).strip()
        return f"{head}, {tail}" if tail else head

    if is_corporate(name):
        return name

    words = name.split()
    if len(words) < 2:
        return name

    start = len(words) - 1
    while start > 1 and words[start - 1].lower().strip(".") in NAME_PARTICLES:
        start -= 1
    surname = " ".join(words[start:])
    given = " ".join(words[:start])
    return f"{surname}, {given}"


def clean_serial(value: str) -> str:
    """Remove os rótulos ISSN-/EISSN-/ISBN- do ERIC e descarta lixo ("None")."""
    number = re.sub(r"^\s*(?:E?ISSN|ISBN)\s*-\s*", "", value, flags=re.I).strip()
    number = re.sub(r"\s+", "-", number)
    if not number or number.lower() == "none" or not re.search(r"\d", number):
        return ""
    return number


def build_sn(issns: list[str], isbns: list[str], ty: str) -> str:
    """SN única por registro: ISSN "(Electronic),(Print)" em JOUR, ISBN nos demais."""
    electronic: list[str] = []
    printed: list[str] = []
    for issn in issns:
        number = clean_serial(issn)
        if not number:
            continue
        if re.match(r"^\s*EISSN\s*-", issn, flags=re.I):
            electronic.append(number)
        else:
            printed.append(number)
    serial = ",".join(
        [f"{v}(Electronic)" for v in dict.fromkeys(electronic)]
        + [f"{v}(Print)" for v in dict.fromkeys(printed)]
    )
    book = "; ".join(
        dict.fromkeys(filter(None, (clean_serial(isbn) for isbn in isbns)))
    )
    if ty == "JOUR":
        return serial or book
    return book or serial


def doi_from_aid(aid: str) -> str | None:
    aid_l = aid.lower()
    if "10." in aid_l:
        idx = aid_l.find("10.")
        doi = aid[idx:].split()[0].rstrip(".)],")
        if doi.startswith("10."):
            return doi
    return None


def record_to_ris(record: str) -> str:
    """Ordem de tags idêntica a psycnet.ris:

    TY, PY, ID, TI, JF, AU, VL, IS, SP, EP, PB, SN, AB, KW*, M3, DO, ER
    """
    fields = parse_fields(record)
    by_tag: dict[str, list[str]] = {}
    for tag, val in fields:
        by_tag.setdefault(tag, []).append(val)

    def first(tag: str) -> str:
        for value in by_tag.get(tag, []):
            if value:
                return value
        return ""

    ty = infer_ty(by_tag.get("PT", []))
    lines: list[str] = [f"TY  - {ty}"]

    year = year_from_dp(first("DP"))
    if year:
        lines.append(f"PY  - {year}")

    oid = first("OID")
    if oid:
        lines.append(f"ID  - {oid}")

    title = first("TI")
    if title:
        lines.append(f"TI  - {title}")

    # No ERIC, JT é o periódico em artigos e a editora nos demais tipos.
    source = first("JT")
    if source and ty == "JOUR":
        lines.append(f"JF  - {source}")

    seen_authors: set[str] = set()
    for raw_au in by_tag.get("AU", []):
        au = normalize_author(raw_au)
        if au and au not in seen_authors:
            seen_authors.add(au)
            lines.append(f"AU  - {au}")

    volume = first("VI")
    if volume:
        lines.append(f"VL  - {volume}")
    issue = first("IP")
    if issue:
        lines.append(f"IS  - {issue}")
    sp, ep = pages_to_sp_ep(first("PG"))
    if sp and ep:
        lines.append(f"SP  - {sp}")
        lines.append(f"EP  - {ep}")

    if source and ty != "JOUR":
        lines.append(f"PB  - {source}")

    sn = build_sn(by_tag.get("ISSN", []), by_tag.get("ISBN", []), ty)
    if sn:
        lines.append(f"SN  - {sn}")

    abstract = first("AB")
    if abstract:
        lines.append(f"AB  - {abstract}")

    seen_kw: set[str] = set()
    for ot in by_tag.get("OT", []):
        if ot and ot not in seen_kw:
            seen_kw.add(ot)
            lines.append(f"KW  - {ot}")

    doi = ""
    for aid in by_tag.get("AID", []):
        doi = doi_from_aid(aid) or ""
        if doi:
            break
    if doi:
        lines.append(f"M3  - doi:{doi}")
        lines.append(f"DO  - {doi}")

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

    # psycnet.ris traz PY em todos os registros; ERIC marca data desconhecida
    # como "DP - 0" e esses registros não têm ano recuperável.
    dated: list[str] = []
    undated = 0
    for rec in unique:
        if year_from_dp(" ".join(field_values(rec, "DP"))):
            dated.append(rec)
            continue
        undated += 1
        oid = (field_values(rec, "OID") or ["?"])[0]
        ti = (field_values(rec, "TI") or [""])[0][:80]
        logger.log(f"DROPPED (no publication year): {oid} — {ti}")
    unique = dated
    logger.log(f"Records without year removed: {undated}")
    logger.log(f"Records kept for export: {len(unique)}")

    OUT_NBIB.write_text("\n".join(unique) + "\n", encoding="utf-8")
    ris_blocks = [record_to_ris(r) for r in unique]
    OUT_RIS.write_text("\n\n".join(ris_blocks) + "\n", encoding="utf-8", newline="\r\n")

    tag_counts: dict[str, int] = {}
    ty_counts: dict[str, int] = {}
    no_year = 0
    for block in ris_blocks:
        tags = [line.split("  -")[0] for line in block.split("\n")]
        for tag in tags:
            tag_counts[tag] = tag_counts.get(tag, 0) + 1
        ty = block.split("\n")[0][6:]
        ty_counts[ty] = ty_counts.get(ty, 0) + 1
        if "PY" not in tags:
            no_year += 1
    logger.log("--- RIS structure (mirrors psycnet.ris) ---")
    logger.log(f"Tags used: {dict(sorted(tag_counts.items()))}")
    logger.log(f"Reference types: {ty_counts}")
    logger.log(f"Records without PY (no date in ERIC source): {no_year}")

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
