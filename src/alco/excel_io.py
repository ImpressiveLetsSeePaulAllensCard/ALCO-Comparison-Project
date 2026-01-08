'''
This module is responsible for ALL interaction with the Excel workbook
It:
    -Loads the baseline workbook (read-only)
    -Locates the correct header row
    -Map canonical field keys to Excel columns (via mapping.yaml)
    -Locate the correct insitution row
    -Parse existing rate values from Excel cells
    -Compares old and new values
    -Writes updated values and applies highlight formatting
    -DOES NOT write to a new file
'''
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from openpyxl import load_workbook
from openpyxl.worksheet.worksheet import Worksheet
from openpyxl.styles import PatternFill

from alco.compare import classify_change
from alco.models import UpdateResult
from alco.config_loader import MappingConfig, FieldMapping

import re


FILL_INCREASE = PatternFill(fill_type="solid", fgColor="FFF2CC")  # yellow
FILL_DECREASE = PatternFill(fill_type="solid", fgColor="C6EFCE")  # green
FILL_CLEAR = PatternFill(fill_type=None)



import re

def _norm(v: Any) -> str:
    """
    Normalize text for matching Excel headers reliably:
    - convert to string
    - replace non-breaking space and zero-width space
    - collapse all whitespace (spaces/newlines/tabs) into single spaces
    - lowercase
    """
    if v is None:
        return ""
    s = str(v)

    # Handle common hidden characters from Excel exports / formatting
    s = s.replace("\u00A0", " ")  # non-breaking space
    s = s.replace("\u200B", "")   # zero-width space

    s = s.strip()
    s = re.sub(r"\s+", " ", s)    # collapse all whitespace
    return s.lower()

def parse_percent(v: Any) -> Optional[float]:
    '''
    Parse a cell value into a numeric percent
    '''
    if v is None:
        return None
    if isinstance(v, (int, float)):
        v = float(v)
        return v * 100.0 if 0 <= v <= 1.0 else v

    s = str(v).strip()
    if not s:
        return None
    s = s.replace("%", "").replace(",", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def write_percent(cell, value: float) -> None:
    '''
    Write a percent value to an Excel cell using proper Excel formatting
    '''
    cell.value = value / 100.0
    cell.number_format = "0.00%"


def load_baseline(path: Path):
    '''
    Loads the baseline Excel workbook
    Return the workbook, active worksheet
    '''
    wb = load_workbook(path)
    return wb, wb.active


def find_header_row(ws: Worksheet, required_header: str, scan_rows: int = 30) -> int:
    '''
    Locate the row index containing the required header 
    (e.g. "Financial Institution")
    '''
    target = _norm(required_header)
    for r in range(1, min(scan_rows, ws.max_row) + 1):
        for c in range(1, ws.max_column + 1):
            if _norm(ws.cell(r, c).value) == target:
                return r
    raise RuntimeError(f"Could not find header '{required_header}' within first {scan_rows} rows.")


def build_col_map(ws: Worksheet, header_row: int) -> Dict[str, int]:
    '''
    Build a mapping of normalized header text -> column index.
    Example:
        {
        "auto_loans": 7,
        "$2,500+ mm(apy)": 8,
        }
    Basically just gets your new spreadsheet indexed properly
    Auto loans is column 7, $2,500+ MM (APY) is column 8 etc.
    '''
    col_map: Dict[str, int] = {}
    for c in range(1, ws.max_column + 1):
        h = _norm(ws.cell(header_row, c).value)
        if h:
            col_map[h] = c
    return col_map


def find_institution_row(ws: Worksheet, header_row: int, inst_col: int, institution_name: str) -> Optional[int]:
    '''
    Find the row index for a given financial insitution name
    Matching is case-insensitive and whitespace normalized
    '''
    target = institution_name.strip().lower()
    for r in range(header_row + 1, ws.max_row + 1):
        if _norm(ws.cell(r, inst_col).value) == target:
            return r
    return None


def resolve_field_column(col_map: Dict[str, int], field: FieldMapping) -> Optional[int]:
    """
    Find the Excel column for a canonical field using:
      1) header match
      2) alias match
    Matching uses the same normalization as the header scan (collapses whitespace).
    """
    candidates = [field.header] + list(field.aliases)
    for name in candidates:
        k = _norm(name)  # <-- IMPORTANT: use the same normalization
        if k in col_map:
            return col_map[k]
    return None



def apply_updates_canonical(
    ws: Worksheet,
    institution_name: str,
    updates_by_key: Dict[str, float],
    mapping: MappingConfig,
    *,
    tolerance: float = 0.0005,
) -> list[UpdateResult]:
    """
    updates_by_key: {"mm_2500_apy": 0.80, "auto_loans_apr": 5.70}
    """
    header_row = find_header_row(ws, mapping.required_header)
    col_map = build_col_map(ws, header_row)

    inst_col = col_map.get(_norm(mapping.required_header))

    if not inst_col:
        raise RuntimeError(f"Required column '{mapping.required_header}' not found in header row.")

    inst_row = find_institution_row(ws, header_row, inst_col, institution_name)
    if inst_row is None:
        raise RuntimeError(f"Institution '{institution_name}' not found under '{mapping.required_header}' column.")

    results: list[UpdateResult] = []

    for key, new_val in updates_by_key.items():
        if key not in mapping.fields:
            # Unknown canonical key
            results.append(UpdateResult(institution_name, key, None, float(new_val), "missing_header"))
            continue

        field = mapping.fields[key]
        col = resolve_field_column(col_map, field)
        if col is None:
            results.append(UpdateResult(institution_name, key, None, float(new_val), "missing_header"))
            continue

        cell = ws.cell(inst_row, col)

        old_val = parse_percent(cell.value)
        new_val_f = float(new_val)
        status = classify_change(old_val, new_val_f, tolerance=tolerance)

        write_percent(cell, new_val_f)

        if status == "increase":
            cell.fill = FILL_INCREASE
        elif status == "decrease":
            cell.fill = FILL_DECREASE
        else:
            cell.fill = FILL_CLEAR

        results.append(UpdateResult(institution_name, key, old_val, new_val_f, status))

    return results


def print_headers(ws: Worksheet, required_header: str) -> None:
    """
    Helper: prints the header row exactly as seen in Excel, so you can build mapping.yaml quickly.
    """
    header_row = find_header_row(ws, required_header)
    headers = []
    for c in range(1, ws.max_column + 1):
        v = ws.cell(header_row, c).value
        if v is None:
            continue
        headers.append(str(v).strip())
    print("\nDetected header row entries:\n")
    for h in headers:
        print(f"  - {h}")
    print()
