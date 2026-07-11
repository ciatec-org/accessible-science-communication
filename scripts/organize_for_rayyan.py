#!/usr/bin/env python3
"""
Reorganiza data/ em (legado — já aplicado na estrutura atual do repo):
  data/raw/          — exports originais por fonte
  data/normalized/   — um arquivo Rayyan-ready por fonte
  scripts/           — scripts de conversão/busca

Formatos aceitos pelo Rayyan: RIS, BibTeX, EndNote, CSV, PubMed/MEDLINE (.nbib).
Preferimos RIS (ou .nbib para ERIC/PubMed).
"""

from __future__ import annotations

import csv
import re
import shutil
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
DATA = ROOT / "data"
SOURCE = DATA / "raw"
READY = DATA / "normalized"
SCRIPTS_DIR = ROOT / "scripts"

# Pastas atuais de fonte (antes da reorganização)
SOURCE_DIRS = [
    "bvs",
    "cinahl",
    "embase",
    "eric",
    "google_schollar",  # typo histórico; destino: google_scholar
    "lilacs",
    "lista",
    "open_alex",
    "psycnet",
    "pubmed",
    "scielo",
    "scopus",
    "socindex",
    "web_of_science",
]

SCRIPT_FILES = [
    "embase/embase_xml_to_ris.py",
    "eric/eric_merge_nbib.py",
    "open_alex/search_open_alex_api.py",
    "web_of_science/wos_to_ris.py",
]


def ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def log(msg: str) -> None:
    print(f"[{ts()}] {msg}")


def ensure_dirs() -> None:
    SOURCE.mkdir(exist_ok=True)
    READY.mkdir(exist_ok=True)
    SCRIPTS_DIR.mkdir(exist_ok=True)


def move_sources() -> None:
    """Move pastas de fonte para source/, corrigindo google_schollar -> google_scholar."""
    for name in SOURCE_DIRS:
        src = DATA / name
        if not src.is_dir():
            continue
        dest_name = "google_scholar" if name == "google_schollar" else name
        dest = SOURCE / dest_name
        if dest.exists():
            log(f"Já existe: {dest.relative_to(DATA)} — pulando move")
            continue
        log(f"Movendo {name}/ -> source/{dest_name}/")
        shutil.move(str(src), str(dest))


def move_scripts() -> None:
    for rel in SCRIPT_FILES:
        src = DATA / rel
        # após move_sources, scripts estão em source/
        alt = SOURCE / rel
        path = src if src.is_file() else alt
        if not path.is_file():
            log(f"Script não encontrado: {rel}")
            continue
        dest = SCRIPTS_DIR / path.name
        if dest.exists():
            log(f"Script já em scripts/: {path.name}")
            # remove cópia residual na pasta de fonte
            if path.resolve() != dest.resolve():
                path.unlink()
            continue
        log(f"Movendo script {path} -> scripts/{path.name}")
        shutil.move(str(path), str(dest))


def copy_file(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size == src.stat().st_size:
        log(f"  OK (já existe): {dest.name}")
        return
    shutil.copy2(src, dest)
    log(f"  Copiado: {src.name} -> ready_for_analysis/{dest.name}")


def split_ris_records(text: str) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # remove header de provedor (linhas antes do primeiro TY)
    idx = text.find("TY  -")
    if idx == -1:
        idx = text.find("TY -")
    if idx > 0:
        text = text[idx:]
    parts = re.split(r"(?=^TY\s+-)", text, flags=re.MULTILINE)
    return [p.strip() for p in parts if p.strip() and p.strip().startswith("TY")]


def ris_id(block: str) -> str | None:
    for line in block.splitlines():
        if line.startswith("ID  -") or line.startswith("ID -"):
            return line.split("-", 1)[1].strip().lower()
        if line.startswith("AN  -") or line.startswith("AN -"):
            return "an:" + line.split("-", 1)[1].strip().lower()
        if line.startswith("DO  -") or line.startswith("DO -"):
            return "doi:" + line.split("-", 1)[1].strip().lower()
    # fallback: título
    for line in block.splitlines():
        if line.startswith("T1  -") or line.startswith("TI  -") or line.startswith("T1 -") or line.startswith("TI -"):
            return "ti:" + line.split("-", 1)[1].strip().lower()
    return None


def merge_ris_files(files: list[Path], out: Path) -> tuple[int, int]:
    seen: set[str] = set()
    unique: list[str] = []
    total = 0
    for f in files:
        text = f.read_text(encoding="utf-8", errors="replace")
        for block in split_ris_records(text):
            total += 1
            key = ris_id(block) or f"raw:{hash(block)}"
            if key in seen:
                continue
            seen.add(key)
            if not block.rstrip().endswith("ER  -") and "ER  -" not in block:
                block = block.rstrip() + "\nER  - "
            unique.append(block)
    out.write_text("\n\n".join(unique) + "\n", encoding="utf-8")
    return total, len(unique)


def ebsco_xml_to_ris(xml_path: Path, out: Path, db_label: str) -> int:
    records: list[str] = []
    for _event, elem in ET.iterparse(xml_path, events=("end",)):
        if elem.tag != "record":
            continue

        def text(tag: str) -> str:
            el = elem.find(tag)
            return (el.text or "").strip() if el is not None else ""

        ty = text("isiType") or "JOUR"
        title = text("title")
        journal = text("source")
        abstract = text("abstract")
        doi = text("doi")
        year = (text("publicationDate") or "")[:4]
        vol = text("volume")
        iss = text("issue")
        sp = text("pageStart")
        ep = text("pageEnd")
        issn = text("issns")
        lang = text("language")
        url = text("plink")
        an = text("an")
        authors = text("contributors")
        subjects = text("subjects")

        lines = [f"TY  - {ty}"]
        if authors:
            for au in re.split(r"\s*;\s*", authors):
                au = au.strip()
                if au:
                    lines.append(f"AU  - {au}")
        if title:
            lines.append(f"TI  - {title}")
        if journal:
            lines.append(f"T2  - {journal}")
            lines.append(f"JO  - {journal}")
        if abstract:
            lines.append(f"AB  - {abstract}")
        if subjects:
            for kw in re.split(r"\s*;\s*", subjects):
                kw = kw.strip()
                if kw:
                    lines.append(f"KW  - {kw}")
        if year:
            lines.append(f"PY  - {year}")
            lines.append(f"Y1  - {year}")
        if vol:
            lines.append(f"VL  - {vol}")
        if iss:
            lines.append(f"IS  - {iss}")
        if sp:
            lines.append(f"SP  - {sp}")
        if ep:
            lines.append(f"EP  - {ep}")
        if doi:
            lines.append(f"DO  - {doi}")
        if issn:
            lines.append(f"SN  - {issn}")
        if lang:
            lines.append(f"LA  - {lang}")
        if url:
            lines.append(f"UR  - {url}")
        if an:
            lines.append(f"AN  - {db_label}:{an}")
        lines.append("ER  - ")
        records.append("\n".join(lines))
        elem.clear()

    out.write_text("\n\n".join(records) + "\n", encoding="utf-8")
    return len(records)


def pop_csv_to_ris(csv_path: Path, out: Path) -> int:
    """Converte CSV do Publish or Perish para RIS."""
    records: list[str] = []
    seen: set[str] = set()
    with csv_path.open(encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            title = (row.get("Title") or "").strip()
            doi = (row.get("DOI") or "").strip()
            key = (doi.lower() if doi else "") or ("ti:" + title.lower())
            if not title or key in seen:
                continue
            seen.add(key)

            authors = (row.get("Authors") or "").strip()
            year = (row.get("Year") or "").strip()
            source = (row.get("Source") or "").strip()
            abstract = (row.get("Abstract") or "").strip()
            url = (row.get("ArticleURL") or row.get("FullTextURL") or "").strip()
            issn = (row.get("ISSN") or "").strip()
            vol = (row.get("Volume") or "").strip()
            iss = (row.get("Issue") or "").strip()
            sp = (row.get("StartPage") or "").strip()
            ep = (row.get("EndPage") or "").strip()
            typ = (row.get("Type") or "").strip().lower()

            ty = "JOUR"
            if "book" in typ:
                ty = "BOOK"
            elif "confer" in typ or "proceed" in typ:
                ty = "CONF"

            lines = [f"TY  - {ty}"]
            if authors:
                for au in re.split(r"\s*,\s*", authors):
                    au = au.strip()
                    if au:
                        lines.append(f"AU  - {au}")
            lines.append(f"TI  - {title}")
            if source:
                lines.append(f"T2  - {source}")
                lines.append(f"JO  - {source}")
            if abstract:
                lines.append(f"AB  - {abstract}")
            if year:
                lines.append(f"PY  - {year}")
                lines.append(f"Y1  - {year}")
            if vol:
                lines.append(f"VL  - {vol}")
            if iss:
                lines.append(f"IS  - {iss}")
            if sp:
                lines.append(f"SP  - {sp}")
            if ep:
                lines.append(f"EP  - {ep}")
            if doi:
                lines.append(f"DO  - {doi}")
            if issn:
                lines.append(f"SN  - {issn}")
            if url:
                lines.append(f"UR  - {url}")
            lines.append("ER  - ")
            records.append("\n".join(lines))

    out.write_text("\n\n".join(records) + "\n", encoding="utf-8")
    return len(records)


def build_ready_files() -> None:
    log("Gerando arquivos em ready_for_analysis/")

    # --- cópias diretas (já Rayyan-ready) ---
    direct = [
        (SOURCE / "bvs" / "bvs-260710.ris", READY / "bvs.ris"),
        (SOURCE / "cinahl" / "4ffdb54f-3898-4ccc-ae38-3906b4957b51.ris", READY / "cinahl.ris"),
        (SOURCE / "embase" / "embase_merged.ris", READY / "embase.ris"),
        (SOURCE / "eric" / "eric_all.nbib", READY / "eric.nbib"),
        (SOURCE / "lilacs" / "lilacs_260710.ris", READY / "lilacs.ris"),
        (SOURCE / "open_alex" / "openalex_results.ris", READY / "open_alex.ris"),
        (SOURCE / "scielo" / "scielo-260710.ris", READY / "scielo.ris"),
        (
            SOURCE / "scopus" / "scopus_export_Jul 10-2026_52f1c535-6280-4b08-bb5a-79a9db0c51da.ris",
            READY / "scopus.ris",
        ),
        (SOURCE / "web_of_science" / "wos_merged.ris", READY / "web_of_science.ris"),
        (SOURCE / "pubmed" / "pubmed-pubmed-Personswit-set.txt", READY / "pubmed.nbib"),
    ]
    for src, dest in direct:
        if src.is_file():
            copy_file(src, dest)
        else:
            log(f"  AVISO: não encontrado {src}")

    # --- PsycNET: merge + dedup ---
    psyc_dir = SOURCE / "psycnet"
    if psyc_dir.is_dir():
        files = sorted(psyc_dir.glob("*.ris"))
        # preferir lotes sem sobreposição óbvia: excluir 1001-1100 se 1001-2000 existir
        files = [f for f in files if f.name != "1001-1100-PsycNET_Export.ris"]
        out = READY / "psycnet.ris"
        total, unique = merge_ris_files(files, out)
        log(f"  PsycNET: {total} lidos -> {unique} únicos -> {out.name}")

    # --- SocINDEX / LISTA: EBSCO XML -> RIS ---
    soc = list((SOURCE / "socindex").glob("*.xml"))
    if soc:
        n = ebsco_xml_to_ris(soc[0], READY / "socindex.ris", "SocINDEX")
        log(f"  SocINDEX: {n} registros -> socindex.ris")

    lista = list((SOURCE / "lista").glob("*.xml"))
    if lista:
        n = ebsco_xml_to_ris(lista[0], READY / "lista.ris", "LISTA")
        log(f"  LISTA: {n} registros -> lista.ris")

    # --- Google Scholar: PoP CSV -> RIS (usar o maior arquivo) ---
    gs = SOURCE / "google_scholar"
    if gs.is_dir():
        csvs = sorted(gs.glob("*.csv"), key=lambda p: p.stat().st_size, reverse=True)
        if csvs:
            n = pop_csv_to_ris(csvs[0], READY / "google_scholar.ris")
            log(f"  Google Scholar: {n} registros de {csvs[0].name} -> google_scholar.ris")


def update_script_paths() -> None:
    """Ajusta DIR/OUTPUT nos scripts movidos para apontar source/ e ready_for_analysis/."""
    mapping = {
        "wos_to_ris.py": {
            "old_dir": 'DIR = Path(__file__).resolve().parent',
            "new_block": (
                'SCRIPTS = Path(__file__).resolve().parent\n'
                'DATA = SCRIPTS.parent\n'
                'DIR = ROOT / "data" / "raw" / "web_of_science"\n'
                'READY = ROOT / "data" / "normalized"'
            ),
            "out_ris": 'OUT_RIS = READY / "web_of_science.ris"',
            "out_ris_old": 'OUT_RIS = DIR / "wos_merged.ris"',
        },
        "embase_xml_to_ris.py": {
            "old_dir": 'DIR = Path(__file__).resolve().parent',
            "new_block": (
                'SCRIPTS = Path(__file__).resolve().parent\n'
                'DATA = SCRIPTS.parent\n'
                'DIR = ROOT / "data" / "raw" / "embase"\n'
                'READY = ROOT / "data" / "normalized"'
            ),
            "out_ris": 'OUT_RIS = READY / "embase.ris"',
            "out_ris_old": 'OUT_RIS = DIR / "embase_merged.ris"',
        },
        "eric_merge_nbib.py": {
            "old_dir": 'DIR = Path(__file__).resolve().parent',
            "new_block": (
                'SCRIPTS = Path(__file__).resolve().parent\n'
                'DATA = SCRIPTS.parent\n'
                'DIR = ROOT / "data" / "raw" / "eric"\n'
                'READY = ROOT / "data" / "normalized"'
            ),
            "out_nbib": 'OUT_NBIB = READY / "eric.nbib"',
            "out_nbib_old": 'OUT_NBIB = DIR / "eric_all.nbib"',
        },
        "search_open_alex_api.py": {
            "old_dir": 'DIR = Path(__file__).resolve().parent',
            "new_block": (
                'SCRIPTS = Path(__file__).resolve().parent\n'
                'DATA = SCRIPTS.parent\n'
                'DIR = ROOT / "data" / "raw" / "open_alex"\n'
                'READY = ROOT / "data" / "normalized"'
            ),
        },
    }

    for name, cfg in mapping.items():
        path = SCRIPTS_DIR / name
        if not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        if 'data" / "raw"' in text or 'DATA / "raw"' in text or 'DATA / "source"' in text:
            log(f"Script já atualizado: {name}")
            continue
        text = text.replace(cfg["old_dir"], cfg["new_block"], 1)
        if "out_ris_old" in cfg:
            text = text.replace(cfg["out_ris_old"], cfg["out_ris"])
        if "out_nbib_old" in cfg:
            text = text.replace(cfg["out_nbib_old"], cfg["out_nbib"])
        if name == "search_open_alex_api.py":
            text = text.replace(
                'OUTPUT_RIS = DIR / "openalex_results.ris"',
                'OUTPUT_RIS = READY / "open_alex.ris"',
            )
            # CSV/JSON/log continuam em source/open_alex
        path.write_text(text, encoding="utf-8")
        log(f"Paths atualizados: {name}")


def main() -> None:
    log("Início da reorganização data/")
    ensure_dirs()
    move_sources()
    move_scripts()
    build_ready_files()
    update_script_paths()
    log("Concluído.")
    log(f"source/: {SOURCE}")
    log(f"ready_for_analysis/: {READY}")
    for f in sorted(READY.iterdir()):
        mb = f.stat().st_size / (1024 * 1024)
        log(f"  {f.name} ({mb:.2f} MB)")


if __name__ == "__main__":
    main()
