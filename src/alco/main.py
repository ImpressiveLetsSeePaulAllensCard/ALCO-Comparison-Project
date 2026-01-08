'''
Entry Point, loads the current excel spreadsheet
Calls excel_io_apply_updates() for each institution
excel_io compares old and new data
Writes a new workbook to data/output
Prints a summary to the terminal
No web scrapping implemented yet
'''

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from alco.excel_io import load_baseline, apply_updates_canonical, print_headers
from alco.config_loader import load_mapping_config


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def main() -> None:
    root = project_root()

    baseline = root / "data" / "input" / "baseline.xlsx"
    out_dir = root / "data" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)

    mapping_path = root / "config" / "mapping.yaml"
    mapping = load_mapping_config(mapping_path)

    wb, ws = load_baseline(baseline)

    # Optional: print headers to help you tune mapping.yaml
    # Uncomment once if needed:
    print_headers(ws, mapping.required_header)

    # Mock scraped data, now using canonical keys (stable!)
    new_rates = {
        "Space Age CU": {
            "auto_loans_apr": 5.70,
            "rec_vehicle_loans_apr": 8.24,
            "mm_2500_apy": 0.80,
            "mm_10000_apy": 0.90,
        },
        "Bellco CU": {
            "auto_loans_apr": 5.74,
            "mm_10000_apy": 2.70,
        },
    }

    all_results = []
    for inst, updates in new_rates.items():
        all_results.extend(apply_updates_canonical(ws, inst, updates, mapping))

    ts = datetime.now().strftime("%Y-%m-%d_%H%M")
    out_path = out_dir / f"rates_updated_{ts}.xlsx"
    wb.save(out_path)

    print(f"\nSaved: {out_path}\n")
    for r in all_results:
        if r.status != "no_change":
            print(f"[{r.status.upper():>13}] {r.institution} | {r.header} | {r.old} -> {r.new}")


if __name__ == "__main__":
    main()
