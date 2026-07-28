#!/usr/bin/env python3
"""Merge PsycNET exports (.ris) into data/normalized/psycnet.ris, Rayyan-ready.

Applies APA export clean-up:
  - drop non-RIS tags (DESCRIPTORS)
  - PMID → AN
  - T1/A1/N2 → TI/AU/AB
  - Y1 → PY
  - insert TY  - JOUR when missing
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent
DIR = ROOT / "data" / "raw" / "psycnet"
READY = ROOT / "data" / "normalized"
OUT_RIS = READY / "psycnet.ris"
# batch covered by 1001-2000
SKIP_FILES = {"1001-1100-PsycNET_Export.ris"}

TAG_MAP = {
    "T1": "TI",
    "A1": "AU",
    "A2": "AU",
    "A3": "AU",
    "A4": "AU",
    "N2": "AB",
}
DROP_PREFIXES = ("DESCRIPTORS",)


def ts() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def split_records(text: str) -> list[list[str]]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    records: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        current.append(line)
        if line.startswith("ER  -"):
            records.append(current)
            current = []
    if current and any(l.strip() for l in current):
        records.append(current)
    return records


def is_ris_tag_line(line: str) -> bool:
    return len(line) >= 6 and line[2:6] == "  - "


def normalize_record(lines: list[str]) -> list[str]:
    out: list[str] = []
    has_ty = False
    has_py = False
    y1_value: str | None = None

    for line in lines:
        if not line.strip():
            continue
        if any(line.startswith(p) for p in DROP_PREFIXES):
            continue
        if line.startswith("PMID  -") or line.startswith("PMID-"):
            val = line.split("-", 1)[1].strip() if "-" in line else ""
            if val:
                out.append(f"AN  - {val}")
            continue
        if line.startswith("ER  -"):
            continue
        if not is_ris_tag_line(line):
            continue

        tag = line[:2]
        val = line[6:]
        if tag == "TY":
            has_ty = True
            out.append(line)
            continue
        if tag == "Y1":
            y1_value = val.strip()
            continue
        if tag == "PY":
            has_py = True
            out.append(line)
            continue
        mapped = TAG_MAP.get(tag, tag)
        out.append(f"{mapped}  - {val}")

    if not has_ty:
        out.insert(0, "TY  - JOUR")
    if not has_py and y1_value:
        insert_at = 1 if out and out[0].startswith("TY  -") else 0
        out.insert(insert_at, f"PY  - {y1_value}")

    out.append("ER  -")
    return out


def record_id(lines: list[str]) -> str | None:
    for line in lines:
        if line.startswith("ID  -"):
            return line[6:].strip().lower()
        if line.startswith("AN  -"):
            return "an:" + line[6:].strip().lower()
        if line.startswith("DO  -"):
            return "doi:" + line[6:].strip().lower()
        if line.startswith("TI  -"):
            return "ti:" + line[6:].strip().lower()
    return None


def build_from_raw() -> tuple[int, int, int]:
    """Return (read, unique, ty_inserted)."""
    READY.mkdir(parents=True, exist_ok=True)
    files = sorted(p for p in DIR.glob("*.ris") if p.name not in SKIP_FILES)
    if not files:
        raise SystemExit(f"No .ris files in {DIR}")

    seen: set[str] = set()
    unique: list[str] = []
    total = 0
    added_ty = 0

    for path in files:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        for raw in split_records(text):
            # skip provider header without ER/fields
            if not any(is_ris_tag_line(l) or l.startswith("DESCRIPTORS") for l in raw):
                continue
            total += 1
            had_ty = any(l.startswith("TY  -") for l in raw)
            norm = normalize_record(raw)
            if not had_ty:
                added_ty += 1
            key = record_id(norm) or f"raw:{hash(tuple(norm))}"
            if key in seen:
                continue
            seen.add(key)
            unique.append("\n".join(norm))

    OUT_RIS.write_text("\n\n".join(unique) + "\n", encoding="utf-8", newline="\r\n")
    return total, len(unique), added_ty


def main() -> None:
    print(f"[{ts()}] PsycNET: reading {DIR}")
    total, n_unique, added_ty = build_from_raw()
    mb = OUT_RIS.stat().st_size / (1024 * 1024)
    print(f"[{ts()}] Read: {total} -> unique: {n_unique} (TY inserted: {added_ty})")
    print(f"[{ts()}] Written: {OUT_RIS} ({mb:.2f} MB)")


if __name__ == "__main__":
    main()
