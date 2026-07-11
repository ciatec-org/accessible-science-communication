#!/usr/bin/env python3
"""Unifica exports ERIC (.nbib) em um único arquivo, com deduplicação por OID."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
DIR = ROOT / "data" / "raw" / "eric"
READY = ROOT / "data" / "normalized"
OUT_NBIB = READY / "eric.nbib"
OUT_LOG = DIR / "eric_merge_report.log"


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
    """Divide .nbib ERIC em registros (começam com OWN -)."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    records: list[list[str]] = []
    current: list[str] = []

    for line in lines:
        if line.startswith("OWN -") or line.startswith("OWN-"):
            if current and any(l.strip() for l in current):
                records.append(current)
            current = [line]
        else:
            if current is not None:
                current.append(line)

    if current and any(l.strip() for l in current):
        records.append(current)

    # normalizar: remover linhas vazias no final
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
            # extrair DOI se presente
            idx = aid_l.find("10.")
            doi = aid[idx:].split()[0].rstrip(".)")
            return ("DOI", doi.lower())
    tis = field_values(record, "TI")
    dps = field_values(record, "DP")
    if tis:
        return ("TI_DP", f"{tis[0].lower().strip()}|{dps[0] if dps else ''}")
    return None


def main() -> None:
    logger = Logger(OUT_LOG)
    logger.log("Início da unificação ERIC (.nbib)")
    logger.log(f"Pasta: {DIR}")

    files = sorted(
        p for p in DIR.glob("*.nbib") if p.name != OUT_NBIB.name
    )
    if not files:
        logger.log("ERRO: nenhum arquivo .nbib encontrado.")
        logger.flush()
        raise SystemExit(1)

    logger.log(f"Arquivos .nbib encontrados: {len(files)}")

    all_recs: list[tuple[str, str]] = []
    per_file: list[tuple[str, int]] = []

    for path in files:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        recs = split_nbib_records(text)
        per_file.append((path.name, len(recs)))
        logger.log(f"Lido: {path.name} -> {len(recs)} registros")
        for rec in recs:
            all_recs.append((path.name, rec))

    total = len(all_recs)
    logger.log(f"Total lido: {total}")

    seen: set[str] = set()
    unique: list[str] = []
    dup_oid = dup_doi = dup_ti = no_key = 0

    for source, rec in all_recs:
        key = dedup_key(rec)
        if key is None:
            no_key += 1
            unique.append(rec)
            ti = (field_values(rec, "TI") or [""])[0][:80]
            logger.log(f"AVISO: sem OID/DOI/TI — mantido (fonte={source}, TI={ti})")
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
    logger.log("--- Resumo da deduplicação ---")
    logger.log(f"Únicos mantidos: {len(unique)}")
    logger.log(
        f"Duplicados removidos: {removed} (OID={dup_oid}, DOI={dup_doi}, TI+DP={dup_ti})"
    )
    logger.log(f"Sem chave (mantidos): {no_key}")

    OUT_NBIB.write_text("\n".join(unique) + "\n", encoding="utf-8")
    size_mb = OUT_NBIB.stat().st_size / (1024 * 1024)

    logger.log("--- Saídas ---")
    logger.log(f"NBIB gerado: {OUT_NBIB.name} ({size_mb:.2f} MB)")
    logger.log(f"Registros no NBIB: {len(unique)}")
    logger.log("Arquivos processados:")
    for name, count in per_file:
        logger.log(f"  - {name}: {count}")
    logger.log(
        "Nota: .nbib já é aceito pelo Rayyan — conversão para RIS não é necessária."
    )
    logger.log("Fim da unificação")
    logger.flush()
    print(f"Log salvo em: {OUT_LOG}")


if __name__ == "__main__":
    main()
