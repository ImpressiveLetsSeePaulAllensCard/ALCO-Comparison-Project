from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Optional

import requests
from bs4 import BeautifulSoup

LOAN_URL = "https://www.spaceagefcu.org/loans/personal/loan-rates"
DEPOSIT_URL = "https://www.spaceagefcu.org/accounts/savings/deposit-rates"


def _percent_to_float(text: str) -> Optional[float]:
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", text or "")
    return float(m.group(1)) if m else None


def _fetch(url: str) -> BeautifulSoup:
    r = requests.get(
        url,
        timeout=25,
        headers={"User-Agent": "Mozilla/5.0 AlcoRateComparison/1.0"},
    )
    r.raise_for_status()
    return BeautifulSoup(r.text, "html.parser")


def scrape_space_age(debug: bool = True) -> Dict[str, Dict[str, float]]:
    """
    Returns:
      {
        "Space Age CU": {
            "auto_loans_apr": 5.70,
            "fixed_rate_second_mortgage": 7.49,
            ...
        }
      }
    """
    inst_name = "Space Age CU"
    updates: Dict[str, float] = {}

    # ---------------- Loan Rates ----------------
    if debug:
        print("\nNow visiting Space Age CU (Loan Rates)…")
        print(f"URL: {LOAN_URL}")

    loan_soup = _fetch(LOAN_URL)
    loan_text = loan_soup.get_text(" ", strip=True)

    markers = ["Auto Loan", "Fixed Rate Second Mortgage", "APR"]
    is_static = all(m.lower() in loan_text.lower() for m in markers)

    if debug:
        print(f"Static HTML check: {'LIKELY STATIC' if is_static else 'MAY BE JS-INJECTED'}")

    loan_table = loan_soup.find("table")
    if not loan_table:
        if debug:
            print("⚠️ No <table> found on Loan Rates page. If you see it in browser, it may be JS-rendered.")
    else:
        wanted = {
            "Auto Loan": "auto_loans_apr",
            "Fixed Rate Second Mortgage": "fixed_rate_second_mortgage",
            "Home Equity Line of Credit": "heloc_apr",
            "Motorcycle Loan": "motorcycle_loans_apr",
            "Rec. Vehicle": "rec_vehicle_loans_apr",
            "Signature Loan": "sig_loans_apr",
        }

        for tr in loan_table.find_all("tr"):
            cells = tr.find_all(["td", "th"])
            if len(cells) < 2:
                continue
            label = cells[0].get_text(" ", strip=True)
            value = cells[1].get_text(" ", strip=True)
            if label in wanted:
                rate = _percent_to_float(value)
                if debug:
                    print(f"  {label}: {value} -> {rate}")
                if rate is not None:
                    updates[wanted[label]] = rate

    # ---------------- Deposit Rates (Money Market tiers) ----------------
    if debug:
        print("\nNow visiting Space Age CU (Deposit Rates)…")
        print(f"URL: {DEPOSIT_URL}")

    dep_soup = _fetch(DEPOSIT_URL)
    dep_text = dep_soup.get_text(" ", strip=True)

    dep_markers = ["Money Market", "APY", "$2,500", "$10,000"]
    dep_static = any(m.lower() in dep_text.lower() for m in dep_markers)

    if debug:
        print(f"Static HTML check: {'LIKELY STATIC' if dep_static else 'MAY BE JS-INJECTED'}")

    # very simple tier parse: look for rows with "$x,xxx" in first cell and % in later cells
    tier_map = {
        2500: "mm_2500_apy",
        10000: "mm_10000_apy",
        25000: "mm_25000_apy",
        50000: "mm_50000_apy",
        100000: "mm_100000_apy",
        250000: "mm_250000_apy",
    }

    found_any_tier = False
    for table in dep_soup.find_all("table"):
        for tr in table.find_all("tr"):
            cells = tr.find_all(["td", "th"])
            if len(cells) < 2:
                continue

            left = cells[0].get_text(" ", strip=True)
            right = " ".join(c.get_text(" ", strip=True) for c in cells[1:])

            m = re.search(r"\$\s*([0-9]{1,3}(?:,[0-9]{3})+)", left)
            if not m:
                continue

            amt = int(m.group(1).replace(",", ""))
            if amt not in tier_map:
                continue

            rate = _percent_to_float(right)
            if debug:
                print(f"  Tier {left}: {right} -> {rate}")

            if rate is not None:
                updates[tier_map[amt]] = rate
                found_any_tier = True

    if debug and not found_any_tier:
        print("⚠️ No MM tiers parsed from <table>. If you see them in browser, they may be JS-rendered.")

    if debug:
        print("\nThe values for various rates are:")
        for k in sorted(updates.keys()):
            print(f"  {k}: {updates[k]}")

    return {inst_name: updates}


def write_scraped_rates_py(scraped: Dict[str, Dict[str, float]], out_path: Path, debug: bool = True) -> None:
    """
    Writes a python file that defines:
      SCRAPED_RATES = {...}

    Atomic write (write temp then replace) to avoid partial files.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_suffix(out_path.suffix + ".tmp")

    # Stable ordering for readability
    lines = []
    lines.append("# Auto-generated by Space Age scraper. Do not edit by hand.\n")
    lines.append("SCRAPED_RATES = {\n")
    for inst in sorted(scraped.keys()):
        lines.append(f'    "{inst}": {{\n')
        inner = scraped[inst]
        for key in sorted(inner.keys()):
            lines.append(f'        "{key}": {inner[key]:.2f},\n')
        lines.append("    },\n")
    lines.append("}\n")

    tmp_path.write_text("".join(lines), encoding="utf-8")
    tmp_path.replace(out_path)

    if debug:
        print(f"\n✅ Wrote scraped rates to: {out_path}")


if __name__ == "__main__":
    scraped = scrape_space_age(debug=True)

    # Write next to your other module files, e.g. src/alco/scraped_rates.py
    here = Path(__file__).resolve()
    project_root = here.parents[3]  # .../src/alco/scrapers -> project root

    out_file = project_root / "data" / "scraped" / "space_age_rates.py"

    write_scraped_rates_py(scraped, out_file, debug=True)

