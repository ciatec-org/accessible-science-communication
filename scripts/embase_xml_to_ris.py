#!/usr/bin/env python3
"""Converte export XML do Embase (Elsevier) em um único RIS, com deduplicação."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
DIR = ROOT / "data" / "raw" / "embase"
READY = ROOT / "data" / "normalized"
OUT_RIS = READY / "embase.ris"
OUT_LOG = DIR / "embase_merge_report.log"

CITATION_TYPE_TO_TY = {
    "ar": "JOUR",
    "ip": "JOUR",
    "re": "JOUR",
    "ed": "JOUR",
    "le": "JOUR",
    "no": "JOUR",
    "cp": "CONF",
    "bk": "BOOK",
    "ch": "CHAP",
    "dp": "JOUR",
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


def local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def elem_text(el: ET.Element | None) -> str:
    if el is None or el.text is None:
        return ""
    return el.text.strip()


def find_first_text(root: ET.Element, name: str) -> str:
    for el in root.iter():
        if local(el.tag) == name and el.text and el.text.strip():
            return el.text.strip()
    return ""


def find_all_texts(root: ET.Element, name: str) -> list[str]:
    out: list[str] = []
    for el in root.iter():
        if local(el.tag) == name and el.text and el.text.strip():
            out.append(el.text.strip())
    return out


def parse_item(item: ET.Element) -> dict:
    doi = find_first_text(item, "doi")
    pui = ""
    pmid = ""
    for el in item.iter():
        if local(el.tag) == "itemid":
            idtype = (el.attrib.get("idtype") or "").upper()
            val = elem_text(el)
            if idtype == "PUI":
                pui = val
            elif idtype == "MEDL":
                pmid = val

    title = find_first_text(item, "titletext")
    journal = find_first_text(item, "sourcetitle")
    issn = find_first_text(item, "issn")
    lang = ""
    for el in item.iter():
        if local(el.tag) == "citation-language":
            lang = el.attrib.get("{http://www.w3.org/XML/1998/namespace}lang") or el.attrib.get("lang") or ""
            break

    ctype = ""
    for el in item.iter():
        if local(el.tag) == "citation-type":
            ctype = el.attrib.get("code") or ""
            break

    year = ""
    for el in item.iter():
        if local(el.tag) == "publicationyear":
            year = el.attrib.get("first") or elem_text(el)
            if year:
                break
    if not year:
        # publicationdate/year (evitar date-delivered etc.: pegar dentro de source)
        for el in item.iter():
            if local(el.tag) == "source":
                for child in el.iter():
                    if local(child.tag) == "year" and elem_text(child):
                        year = elem_text(child)
                        break
                break

    authors: list[str] = []
    for el in item.iter():
        if local(el.tag) != "author":
            continue
        surname = given = initials = ""
        for c in el:
            lt = local(c.tag)
            if lt == "surname":
                surname = elem_text(c)
            elif lt == "given-name":
                given = elem_text(c)
            elif lt == "initials":
                initials = elem_text(c)
        if surname and given:
            authors.append(f"{surname}, {given}")
        elif surname and initials:
            authors.append(f"{surname}, {initials}")
        elif surname:
            authors.append(surname)

    # abstract: juntar ce:para (ignorar publishercopyright)
    abs_parts: list[str] = []
    for el in item.iter():
        if local(el.tag) == "para":
            # texto pode estar em .text e em tails de filhos
            parts = [el.text or ""]
            for child in el:
                if child.tail:
                    parts.append(child.tail)
            text = " ".join(p.strip() for p in parts if p and p.strip())
            if text:
                abs_parts.append(text)
    abstract = " ".join(abs_parts)

    keywords = find_all_texts(item, "author-keyword")
    descriptors = find_all_texts(item, "mainterm")

    volume = find_first_text(item, "volisspag")  # raramente útil sozinho
    # tentar volume/issue/pages se existirem
    vol = iss = sp = ep = ""
    for el in item.iter():
        lt = local(el.tag)
        if lt == "volume":
            vol = elem_text(el) or el.attrib.get("first") or vol
        elif lt == "issue":
            iss = elem_text(el) or el.attrib.get("first") or iss
        elif lt == "first-page":
            sp = elem_text(el) or sp
        elif lt == "last-page":
            ep = elem_text(el) or ep

    fulltext = item.attrib.get("fulltexturl") or ""

    return {
        "doi": doi,
        "pui": pui,
        "pmid": pmid,
        "title": title,
        "journal": journal,
        "issn": issn,
        "lang": lang,
        "ctype": ctype,
        "year": year,
        "authors": authors,
        "abstract": abstract,
        "keywords": keywords,
        "descriptors": descriptors,
        "vol": vol,
        "iss": iss,
        "sp": sp,
        "ep": ep,
        "url": fulltext,
        "_unused_volisspag": volume,
    }


def dedup_key(rec: dict) -> tuple[str, str] | None:
    if rec.get("pui"):
        return ("PUI", rec["pui"])
    if rec.get("doi"):
        return ("DOI", rec["doi"].lower())
    return None


def to_ris(rec: dict) -> str:
    lines: list[str] = []
    ty = CITATION_TYPE_TO_TY.get((rec.get("ctype") or "").lower(), "JOUR")
    lines.append(f"TY  - {ty}")

    for au in rec.get("authors") or []:
        lines.append(f"AU  - {au}")

    if rec.get("title"):
        lines.append(f"TI  - {rec['title']}")
    if rec.get("journal"):
        lines.append(f"T2  - {rec['journal']}")
        lines.append(f"JO  - {rec['journal']}")
    if rec.get("abstract"):
        lines.append(f"AB  - {rec['abstract']}")

    for kw in rec.get("keywords") or []:
        lines.append(f"KW  - {kw}")
    for kw in rec.get("descriptors") or []:
        lines.append(f"KW  - {kw}")

    if rec.get("year"):
        lines.append(f"PY  - {rec['year']}")
        lines.append(f"Y1  - {rec['year']}")
    if rec.get("vol"):
        lines.append(f"VL  - {rec['vol']}")
    if rec.get("iss"):
        lines.append(f"IS  - {rec['iss']}")
    if rec.get("sp"):
        lines.append(f"SP  - {rec['sp']}")
    if rec.get("ep"):
        lines.append(f"EP  - {rec['ep']}")
    if rec.get("doi"):
        lines.append(f"DO  - {rec['doi']}")
    if rec.get("issn"):
        lines.append(f"SN  - {rec['issn']}")
    if rec.get("lang"):
        lines.append(f"LA  - {rec['lang']}")
    if rec.get("url"):
        lines.append(f"UR  - {rec['url']}")
    if rec.get("pui"):
        lines.append(f"AN  - Embase:{rec['pui']}")
    if rec.get("pmid"):
        lines.append(f"AN  - PMID:{rec['pmid']}")
    if rec.get("ctype"):
        lines.append(f"M3  - {rec['ctype']}")

    lines.append("ER  - ")
    return "\n".join(lines)


def iter_records(xml_path: Path):
    for _event, elem in ET.iterparse(xml_path, events=("end",)):
        if local(elem.tag) != "item":
            continue
        # só itens de registro (têm bibrecord)
        if not any(local(c.tag) == "bibrecord" for c in elem):
            elem.clear()
            continue
        yield parse_item(elem)
        elem.clear()


def main() -> None:
    logger = Logger(OUT_LOG)
    logger.log("Início da conversão Embase XML -> RIS")
    logger.log(f"Pasta: {DIR}")

    xml_files = sorted(DIR.glob("*.xml"))
    if not xml_files:
        logger.log("ERRO: nenhum arquivo .xml encontrado.")
        logger.flush()
        raise SystemExit(1)

    logger.log(f"Arquivos .xml encontrados: {len(xml_files)}")

    all_records: list[tuple[str, dict]] = []
    per_file: list[tuple[str, int]] = []

    for path in xml_files:
        count = 0
        for rec in iter_records(path):
            all_records.append((path.name, rec))
            count += 1
        per_file.append((path.name, count))
        logger.log(f"Lido: {path.name} -> {count} registros")

    total_read = len(all_records)
    logger.log(f"Total lido: {total_read}")

    seen: set[str] = set()
    unique: list[dict] = []
    dup_pui = dup_doi = no_key = 0

    for source, rec in all_records:
        key = dedup_key(rec)
        if key is None:
            no_key += 1
            unique.append(rec)
            logger.log(
                f"AVISO: sem PUI/DOI — mantido (fonte={source}, TI={(rec.get('title') or '')[:80]})"
            )
            continue
        kind, value = key
        composite = f"{kind}:{value}"
        if composite in seen:
            if kind == "PUI":
                dup_pui += 1
            else:
                dup_doi += 1
            continue
        seen.add(composite)
        unique.append(rec)

    removed = dup_pui + dup_doi
    logger.log("--- Resumo da deduplicação ---")
    logger.log(f"Únicos mantidos: {len(unique)}")
    logger.log(f"Duplicados removidos: {removed} (PUI={dup_pui}, DOI={dup_doi})")
    logger.log(f"Sem chave PUI/DOI (mantidos): {no_key}")

    ris_blocks = [to_ris(rec) for rec in unique]
    OUT_RIS.write_text("\n\n".join(ris_blocks) + "\n", encoding="utf-8")
    size_mb = OUT_RIS.stat().st_size / (1024 * 1024)

    logger.log("--- Saídas ---")
    logger.log(f"RIS gerado: {OUT_RIS.name} ({size_mb:.2f} MB)")
    logger.log(f"Registros no RIS: {len(unique)}")
    logger.log("Arquivos processados:")
    for name, count in per_file:
        logger.log(f"  - {name}: {count}")
    logger.log("Fim da conversão")
    logger.flush()
    print(f"Log salvo em: {OUT_LOG}")


if __name__ == "__main__":
    main()
