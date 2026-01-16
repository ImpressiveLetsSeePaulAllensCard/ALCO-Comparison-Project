"""
Basically just a test to verify the excel logic is working
"""
from pathlib import Path
import shutil
import openpyxl

from alco.excel_io import apply_updates_canonical
from alco.sample_rates import SAMPLE_RATES
from alco.config_loader import load_mapping_config  # <-- this must exist in your project

# --- Resolve paths relative to THIS file ---
HERE = Path(__file__).resolve().parent          # .../src/alco
PROJECT_ROOT = HERE.parents[1]                 # .../ (project root)

BASELINE = PROJECT_ROOT / "data" / "input" / "baseline.xlsx"
OUTFILE  = PROJECT_ROOT / "data" / "output" / "ALCORates_-_August_2025_LOCAL_TEST.xlsx"
MAPPING_PATH = PROJECT_ROOT / "config" / "mapping.yaml"

def main():
    OUTFILE.parent.mkdir(parents=True, exist_ok=True)

    # Always work on a copy
    shutil.copy(BASELINE, OUTFILE)

    # Load workbook
    wb = openpyxl.load_workbook(OUTFILE)
    ws = wb.active

    # Load mapping.yaml (your canonical -> excel header mapping)
    mapping = load_mapping_config(MAPPING_PATH)

    # Apply updates (one institution at a time)
    all_changes = []
    for institution_name, updates_by_key in SAMPLE_RATES.items():
        results = apply_updates_canonical(ws, institution_name, updates_by_key, mapping)
        all_changes.extend(results)

    # Save results
    wb.save(OUTFILE)

    print("Applied changes:")
    for change in all_changes:
        print(change)

    print(f"\n✅ Test file written to: {OUTFILE}")

if __name__ == "__main__":
    main()
