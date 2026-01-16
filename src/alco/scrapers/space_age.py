from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Optional, Tuple

import requests

DEBUG = True

INSTITUTION = "Space Age CU"

# These are the real data sources (LKCS widget endpoints)
LOAN_WIDGET_URLS = [
    "https://clients.lk-cs.com/id/62126/custom/rates/?r=631&s=2547&id=62126",
    "https://clients.lk-cs.com/id/62126/custom/rates/?r=631&s=2548&id=62126",
]
DEPOSIT_WIDGET_URLS = [
    "https://clients.lk-cs.com/id/62126/custom/rates/?r=632&s=0&id=62126",
    "https://clients.lk-cs.com/id/62126/custom/rates/?r=101&s=295&id=62126",
    "https://clients.lk-cs.com/id/62126/custom/rates/?r=101&s=296&id=62126",
]

HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "text/html, */*",
    "Origin": "https://www.spaceagefcu.org",
}

# Your target keys
MM_TIERS = {
    2500: "mm_2500_apy",
    10000: "mm_10000_apy",
    25000: "mm_25000_apy",
    50000: "mm_50000_apy",
    100000: "mm_100000_apy",
    250000: "mm_250000_apy",
}

LOAN_LABELS = {
    "fixed_rate_second_mortgage_apr": ("fixed", "second", "mortgage"),
    "heloc_apr": ("home", "equity", "line"),
    "sig_loans_apr": ("signature",),
    "motorcycle_loans_apr": ("motorcycle",),
    "rec_vehicle_loans_apr": ("rec", "vehicle"),
    "auto_loans_apr": ("auto",),
}

OUTPUT_KEY_ORDER = [
    "fixed_rate_second_mortgage_apr",
    "heloc_apr",
    "sig_loans_apr",
    "motorcycle_loans_apr",
    "rec_vehicle_loans_apr",
    "auto_loans_apr",
    "mm_2500_apy",
    "mm_10000_apy",
    "mm_25000_apy",
    "mm_50000_apy",
    "mm_100000_apy",
    "mm_250000_apy",
]

#PCT_RE = re.compile(r"(\d{1,2}(?:\.\d{1,4})?)\s*%")

DOLLAR_RE = re.compile(r"\$([\d,]+)")
PCTS_RE = re.compile(r"(\d{1,2}(?:\.\d{1,4})?)\s*%")


ROW_RE = re.compile(
    r"<tr[^>]*>\s*(.*?)\s*</tr>",
    flags=re.I | re.S
)
CELL_RE = re.compile(
    r"<t[dh][^>]*>\s*(.*?)\s*</t[dh]>",
    flags=re.I | re.S
)

def dump_debug(name: str, html: str) -> None:
    if not DEBUG:
        return
    out_dir = default_output_path().parent / "_debug_space_age"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{name}.html").write_text(html, encoding="utf-8")


def fetch_widget_html(url: str, referer: str) -> str:
    headers = dict(HEADERS)
    headers["Referer"] = referer
    r = requests.get(url, headers=headers, timeout=25)
    r.raise_for_status()
    return r.text


def strip_tags(s: str) -> str:
    s = re.sub(r"<(script|style)[\s\S]*?</\1>", " ", s, flags=re.I)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"&nbsp;", " ", s, flags=re.I)
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def parse_first_table_rows(html: str) -> list[list[str]]:
    """
    Very small HTML table parser:
    - finds all <tr>...</tr>
    - splits into <td>/<th> cell texts
    Returns rows as list of cell-text lists.
    """
    rows: list[list[str]] = []
    for tr in ROW_RE.findall(html):
        cells = [strip_tags(c) for c in CELL_RE.findall(tr)]
        cells = [c for c in cells if c]  # drop empties
        if cells:
            rows.append(cells)
    return rows


def find_percents(s: str) -> list[float]:
    vals: list[float] = []
    for m in PCTS_RE.findall(s):
        try:
            vals.append(float(m))
        except ValueError:
            pass
    return vals

def find_first_dollar_amount(s: str) -> Optional[int]:
    m = DOLLAR_RE.search(s)
    if not m:
        return None
    try:
        return int(m.group(1).replace(",", ""))
    except ValueError:
        return None



def extract_loan_rates_from_rows(rows: list[list[str]]) -> Dict[str, float]:
    """
    Matches loan product rows by keyword(s) in first cell (Account Type),
    and grabs the first percent from the rest of the row.
    """
    out: Dict[str, float] = {}
    for row in rows:
        label = row[0].lower()
        rest = " ".join(row[1:])

        for key, kws in LOAN_LABELS.items():
            if key in out:
                continue
            if all(kw.lower() in label for kw in kws):
                pcts = find_percents(rest) or find_percents(" ".join(row))
                if pcts:
                    out[key] = pcts[0]
    return out


def extract_mm_rates_from_rows(rows: list[list[str]]) -> Dict[str, float]:
    """
    Extract Money Market tiers ONLY from the Money Market table, not from other
    deposit tables that may contain similar dollar amounts (e.g., CD minimums).

    Strategy:
    - Find the header row that identifies the MM table (Type / Average Balance / APY / Dividend Rate)
    - Parse subsequent rows until the table ends
    - Identify each tier by the first $ amount in the row (e.g., $10,000 ...)
    - Choose APY as the FIRST percent in the row (layout is APY then Dividend Rate)
    """
    out: Dict[str, float] = {}

    in_mm_table = False
    saw_mm_data = False

    for row in rows:
        row_text = " ".join(row).strip()
        row_lc = row_text.lower()

        # Detect MM table header
        if ("average" in row_lc and "balance" in row_lc and "apy" in row_lc and "dividend" in row_lc):
            in_mm_table = True
            saw_mm_data = False
            continue

        if not in_mm_table:
            continue

        # If we already started collecting MM rows, and we hit a non-MM-looking row,
        # assume we've left the MM table.
        has_dollar = "$" in row_text
        has_pct = "%" in row_text
        if saw_mm_data and not (has_dollar and has_pct):
            break

        # MM data rows should have both $ and % values
        if not (has_dollar and has_pct):
            continue

        saw_mm_data = True

        lower_bound = find_first_dollar_amount(row_text)
        if lower_bound is None:
            continue

        key = MM_TIERS.get(lower_bound)
        if not key or key in out:
            continue

        pcts = find_percents(row_text)
        if not pcts:
            continue

        # Choose APY (first percent column in the MM table)
        out[key] = pcts[0]

        if len(out) == len(MM_TIERS):
            break

    return out



def write_rates_py(path: Path, scraped: Dict[str, Dict[str, float]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    lines = [
        "# Auto-generated by Space Age scraper. Do not edit by hand.\n",
        "SCRAPED_RATES = {\n", 
    ]

    for inst, rates in scraped.items():
        lines.append(f'    "{inst}": {{\n')

        # Write known keys in the exact order requested
        for k in OUTPUT_KEY_ORDER:
            if k in rates:
                lines.append(f"        {k!r}: {rates[k]:.2f},\n")

        # Optional: write any extra scraped keys at the end (stable, sorted)
        extras = sorted(set(rates) - set(OUTPUT_KEY_ORDER))
        for k in extras:
            lines.append(f"        {k!r}: {rates[k]:.2f},\n")

        lines.append("    },\n")

    lines.append("}\n")
    

    path.write_text("".join(lines), encoding="utf-8")




def default_output_path() -> Path:
    # space_age.py is in: <repo>/src/alco/scrapers/space_age.py
    # parents[0]=scrapers, [1]=alco, [2]=src, [3]=<repo>
    repo_root = Path(__file__).resolve().parents[3]
    return repo_root / "data" / "scraped" / "rates.py"



def scrape_space_age() -> Dict[str, Dict[str, float]]:
    # Fetch + parse loan widget tables
    loan_rows: list[list[str]] = []
    for url in LOAN_WIDGET_URLS:
        html = fetch_widget_html(url, referer="https://www.spaceagefcu.org/loans/personal/loan-rates")
        loan_rows.extend(parse_first_table_rows(html))
        

    # Fetch + parse deposit widget tables
    dep_rows: list[list[str]] = []
    for url in DEPOSIT_WIDGET_URLS:
        html = fetch_widget_html(url, referer="https://www.spaceagefcu.org/accounts/savings/deposit-rates")
        dep_rows.extend(parse_first_table_rows(html))

    rates: Dict[str, float] = {}
    rates.update(extract_loan_rates_from_rows(loan_rows))
    rates.update(extract_mm_rates_from_rows(dep_rows))

    return {INSTITUTION: rates}


def main() -> None:
    scraped = scrape_space_age()
    out = default_output_path()
    write_rates_py(out, scraped)

    print(f"✅ Wrote scraped rates to: {out}")
    for k, v in sorted(scraped[INSTITUTION].items()):
        print(f"  - {k}: {v:.2f}")


if __name__ == "__main__":
    main()
