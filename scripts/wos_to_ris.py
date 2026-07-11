#!/usr/bin/env python3
"""Converte exports tagged da Web of Science (.txt) em um único RIS, com deduplicação."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
DIR = ROOT / "data" / "raw" / "web_of_science"
READY = ROOT / "data" / "normalized"
OUT_RIS = READY / "web_of_science.ris"
OUT_LOG = DIR / "wos_merge_report.log"

# PT (WoS) -> TY (RIS)
PT_TO_TY = {
    "J": "JOUR",
    "B": "BOOK",
    "S": "SER",
    "P": "PAT",
    "A": "GEN",
}

# Tags em que cada linha indentada é um novo valor (não continuação do texto)
MULTI_VALUE_TAGS = {
    "AU", "AF", "BA", "BF", "CA", "GP",
    "CR", "C1", "C3", "EM", "RI", "OI", "OI", "NR",
}

# Tag WoS: 2 chars (letra + alfanumérico) + espaço + valor
TAG_RE = re.compile(r"^([A-Z][A-Z0-9]) (.*)$")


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


def parse_wos_file(path: Path) -> list[dict[str, list[str]]]:
    """Parseia arquivo tagged WoS; cada registro é dict tag -> lista de valores."""
    records: list[dict[str, list[str]]] = []
    current: dict[str, list[str]] | None = None
    current_tag: str | None = None

    with path.open(encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            line = raw.rstrip("\n\r")

            if line.startswith("FN ") or line.startswith("VR "):
                continue

            if line.strip() == "ER":
                if current is not None:
                    records.append(current)
                current = None
                current_tag = None
                continue

            m = TAG_RE.match(line)
            if m:
                tag, value = m.group(1), m.group(2)
                if tag == "PT":
                    current = {"PT": [value]}
                    current_tag = "PT"
                elif current is not None:
                    current_tag = tag
                    current.setdefault(tag, []).append(value)
                continue

            # Continuação / valor adicional (linhas indentadas)
            if current is not None and current_tag is not None and line.startswith("  "):
                cont = line.strip()
                if not cont:
                    continue
                values = current.setdefault(current_tag, [])
                if current_tag in MULTI_VALUE_TAGS:
                    values.append(cont)
                elif values:
                    values[-1] = f"{values[-1]} {cont}".strip()
                else:
                    values.append(cont)

    return records


def field_first(rec: dict[str, list[str]], tag: str) -> str:
    vals = rec.get(tag) or []
    return vals[0].strip() if vals else ""


def field_join(rec: dict[str, list[str]], tag: str, sep: str = " ") -> str:
    return sep.join(v.strip() for v in (rec.get(tag) or []) if v.strip())


def dedup_key(rec: dict[str, list[str]]) -> tuple[str, str] | None:
    """Retorna (tipo, chave) ou None se não houver UT nem DOI."""
    ut = field_first(rec, "UT").strip()
    if ut:
        return ("UT", ut.upper())
    doi = field_first(rec, "DI").strip().lower()
    if doi:
        return ("DOI", doi)
    return None


def to_ris(rec: dict[str, list[str]]) -> str:
    lines: list[str] = []
    pt = field_first(rec, "PT") or "J"
    lines.append(f"TY  - {PT_TO_TY.get(pt, 'JOUR')}")

    for au in rec.get("AU") or []:
        au = au.strip()
        if au:
            lines.append(f"AU  - {au}")

    ti = field_join(rec, "TI")
    if ti:
        lines.append(f"TI  - {ti}")

    so = field_join(rec, "SO")
    if so:
        lines.append(f"T2  - {so}")
        lines.append(f"JO  - {so}")

    ab = field_join(rec, "AB")
    if ab:
        lines.append(f"AB  - {ab}")

    for kw_tag in ("DE", "ID"):
        for kw_line in rec.get(kw_tag) or []:
            for kw in kw_line.replace(";", ",").split(","):
                kw = kw.strip()
                if kw:
                    lines.append(f"KW  - {kw}")

    py = field_first(rec, "PY")
    if py:
        lines.append(f"PY  - {py}")
        lines.append(f"Y1  - {py}")

    for tag, ris in (("VL", "VL"), ("IS", "IS"), ("BP", "SP"), ("EP", "EP"), ("DI", "DO"), ("SN", "SN"), ("LA", "LA")):
        val = field_first(rec, tag)
        if val:
            lines.append(f"{ris}  - {val}")

    ut = field_first(rec, "UT")
    if ut:
        lines.append(f"AN  - {ut}")

    dt = field_first(rec, "DT")
    if dt:
        lines.append(f"M3  - {dt}")

    lines.append("ER  - ")
    return "\n".join(lines)


def main() -> None:
    logger = Logger(OUT_LOG)
    logger.log("Início da conversão WoS -> RIS")
    logger.log(f"Pasta: {DIR}")

    txt_files = sorted(DIR.glob("*.txt"))
    if not txt_files:
        logger.log("ERRO: nenhum arquivo .txt encontrado.")
        logger.flush()
        raise SystemExit(1)

    logger.log(f"Arquivos .txt encontrados: {len(txt_files)}")

    all_records: list[tuple[str, dict[str, list[str]]]] = []
    per_file: list[tuple[str, int]] = []

    for path in txt_files:
        recs = parse_wos_file(path)
        per_file.append((path.name, len(recs)))
        logger.log(f"Lido: {path.name} -> {len(recs)} registros")
        for rec in recs:
            all_records.append((path.name, rec))

    total_read = len(all_records)
    logger.log(f"Total lido: {total_read}")

    seen: set[str] = set()
    unique: list[dict[str, list[str]]] = []
    dup_ut = 0
    dup_doi = 0
    no_key = 0

    for source, rec in all_records:
        key = dedup_key(rec)
        if key is None:
            no_key += 1
            unique.append(rec)
            logger.log(
                f"AVISO: sem UT/DOI — mantido (fonte={source}, TI={field_join(rec, 'TI')[:80]})"
            )
            continue

        kind, value = key
        composite = f"{kind}:{value}"
        if composite in seen:
            if kind == "UT":
                dup_ut += 1
            else:
                dup_doi += 1
            continue
        seen.add(composite)
        unique.append(rec)

    removed = dup_ut + dup_doi
    logger.log("--- Resumo da deduplicação ---")
    logger.log(f"Únicos mantidos: {len(unique)}")
    logger.log(f"Duplicados removidos: {removed} (UT={dup_ut}, DOI={dup_doi})")
    logger.log(f"Sem chave UT/DOI (mantidos): {no_key}")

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
