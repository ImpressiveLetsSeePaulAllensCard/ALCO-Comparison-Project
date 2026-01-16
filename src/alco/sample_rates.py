# sample_rates.py to test and see if different parsed data results ina  different and update excel sheet
# Use this as testing for the excel spreadsheet logic


SAMPLE_RATES = {
    "Space Age CU": {
        "auto_loans_apr": 5.95,        # ↑ increase (yellow)
        "mm_50000_apy": 1.10,          # ↓ decrease (green)
        "sig_loans": 10.50             # ↓ decrease (green)
    },
    "The District CU": {
        "rec_vehicle_loans_apr": 8.80, # ↑ increase (yellow)
        "mm_2500_apy": 0.55            # ↓ decrease (green)
    },
    "Bellco CU": {
        "motorcycle_loans_appt": 9.90, # ↓ decrease (green)
        "mm_250000_apy": 3.55          # ↑ increase (yellow)
    }
}
