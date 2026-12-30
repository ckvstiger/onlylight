"""Pure-Python importer for 客戶名冊(台北).xlsx (zero external dependencies).

Reads all worksheets from 客戶名冊(台北).xlsx, normalizes fields, updates
data/clients_seed.json, and upserts clients into SQLite without touching
existing repair tickets.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
EXCEL_PATH = ROOT_DIR / "客戶名冊(台北).xlsx"
SEED_PATH = ROOT_DIR / "data" / "clients_seed.json"
STATIC_JS_PATH = ROOT_DIR / "assets" / "clients-data.js"

NS_MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
NS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS_PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"


def _col_to_index(col_ref: str) -> int:
    idx = 0
    for ch in col_ref:
        if "A" <= ch <= "Z":
            idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def _clean_str(val: Any) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    if re.fullmatch(r"\d+\.0+", s):
        s = s.split(".", 1)[0]
    return s


def _clean_tax_id(val: Any) -> str:
    s = _clean_str(val)
    if not s:
        return ""
    if s.isdigit() and len(s) < 8:
        s = s.zfill(8)
    return s


def _clean_phone(val: Any) -> str:
    s = _clean_str(val)
    if not s:
        return ""
    parts = []
    for line in s.splitlines():
        p = line.strip().rstrip(",").strip()
        if not p:
            continue
        if p.isdigit() and len(p) == 9 and p.startswith("9"):
            p = "0" + p
        parts.append(p)
    return " / ".join(parts)


def parse_xlsx_clients(xlsx_path: Path = EXCEL_PATH) -> list[dict[str, str]]:
    """Parse Taipei client roster workbook using stdlib zipfile + ElementTree."""
    with zipfile.ZipFile(xlsx_path, "r") as zf:
        shared_strings: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sst_root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sst_root.findall(f"{{{NS_MAIN}}}si"):
                texts = [t.text or "" for t in si.iter(f"{{{NS_MAIN}}}t")]
                shared_strings.append("".join(texts))

        wb_root = ET.fromstring(zf.read("xl/workbook.xml"))
        rels_root = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
        rel_map: dict[str, str] = {}
        for rel in rels_root.findall(f"{{{NS_PKG_REL}}}Relationship"):
            rel_map[rel.attrib["Id"]] = rel.attrib["Target"]

        seen_exact: set[tuple[str, str]] = set()
        clients: list[dict[str, str]] = []

        sheets_el = wb_root.find(f"{{{NS_MAIN}}}sheets")
        if sheets_el is None:
            return clients

        for sheet in sheets_el.findall(f"{{{NS_MAIN}}}sheet"):
            sheet_name = sheet.attrib.get("name", "").strip()
            r_id = sheet.attrib.get(f"{{{NS_REL}}}id", "")
            target = rel_map.get(r_id, "")
            if not target:
                continue
            xml_path = target.lstrip("/")
            if not xml_path.startswith("xl/"):
                xml_path = f"xl/{xml_path}"
            if xml_path not in zf.namelist():
                continue

            ws_root = ET.fromstring(zf.read(xml_path))
            sheet_data = ws_root.find(f"{{{NS_MAIN}}}sheetData")
            if sheet_data is None:
                continue

            for row_el in sheet_data.findall(f"{{{NS_MAIN}}}row"):
                row_num = int(row_el.attrib.get("r", "0"))
                if row_num < 3:
                    continue

                row_vals = [""] * 8
                for cell in row_el.findall(f"{{{NS_MAIN}}}c"):
                    ref = cell.attrib.get("r", "")
                    col_letters = "".join(ch for ch in ref if ch.isalpha())
                    col_idx = _col_to_index(col_letters)
                    if col_idx < 0 or col_idx >= 8:
                        continue
                    cell_type = cell.attrib.get("t", "")
                    v_el = cell.find(f"{{{NS_MAIN}}}v")
                    is_el = cell.find(f"{{{NS_MAIN}}}is")
                    val = ""
                    if cell_type == "s" and v_el is not None and v_el.text is not None:
                        s_idx = int(v_el.text)
                        if 0 <= s_idx < len(shared_strings):
                            val = shared_strings[s_idx]
                    elif cell_type == "inlineStr" and is_el is not None:
                        val = "".join(t.text or "" for t in is_el.iter(f"{{{NS_MAIN}}}t"))
                    elif v_el is not None and v_el.text is not None:
                        val = v_el.text
                    row_vals[col_idx] = val

                if not any(v.strip() for v in row_vals):
                    continue

                district = _clean_str(row_vals[0]) or sheet_name
                code = _clean_str(row_vals[1])
                name = _clean_str(row_vals[2])
                if not code or not name:
                    continue

                dedup_key = (code.upper(), name)
                if dedup_key in seen_exact:
                    continue
                seen_exact.add(dedup_key)

                clients.append(
                    {
                        "district": district,
                        "client_code": code,
                        "name": name,
                        "tax_id": _clean_tax_id(row_vals[3]),
                        "contact_name": _clean_str(row_vals[4]),
                        "phone": _clean_phone(row_vals[5]),
                        "fax": _clean_phone(row_vals[6]),
                        "address": _clean_str(row_vals[7]),
                    }
                )

    return clients


def sync_from_excel(db_path: Path | None = None) -> dict[str, int]:
    """Read Excel, update seed JSON, and upsert into SQLite."""
    clients = parse_xlsx_clients(EXCEL_PATH)
    SEED_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(SEED_PATH, "w", encoding="utf-8") as f:
        json.dump(clients, f, ensure_ascii=False, indent=2)

    # Also regenerate GitHub Pages static JS bundle
    STATIC_JS_PATH.parent.mkdir(parents=True, exist_ok=True)
    enriched = [{"id": idx, **c} for idx, c in enumerate(clients, start=1)]
    with open(STATIC_JS_PATH, "w", encoding="utf-8") as f:
        f.write("// Auto-generated from 客戶名冊(台北).xlsx for GitHub Pages static deployment\n")
        f.write("window.ONELIGHT_CLIENTS = ")
        json.dump(enriched, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";\n")

    if db_path is None:
        db_path = ROOT_DIR / "data" / "onelight.db"

    inserted = 0
    updated = 0
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        for c in clients:
            existing = cur.execute(
                "SELECT id FROM clients WHERE UPPER(client_code) = UPPER(?) AND name = ?",
                (c["client_code"], c["name"]),
            ).fetchone()
            if existing:
                cur.execute(
                    """
                    UPDATE clients
                    SET district = ?, tax_id = ?, contact_name = ?, phone = ?, fax = ?, address = ?
                    WHERE id = ?
                    """,
                    (
                        c["district"],
                        c["tax_id"],
                        c["contact_name"],
                        c["phone"],
                        c["fax"],
                        c["address"],
                        existing["id"],
                    ),
                )
                updated += 1
            else:
                cur.execute(
                    """
                    INSERT INTO clients (client_code, district, name, tax_id, contact_name, phone, fax, address)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        c["client_code"],
                        c["district"],
                        c["name"],
                        c["tax_id"],
                        c["contact_name"],
                        c["phone"],
                        c["fax"],
                        c["address"],
                    ),
                )
                inserted += 1
        conn.commit()
    finally:
        conn.close()

    return {"total": len(clients), "inserted": inserted, "updated": updated}


if __name__ == "__main__":
    stats = sync_from_excel()
    print(f"Synced Excel -> SQLite: {stats}")
