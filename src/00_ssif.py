"""Step 0: build the SSIF 2025 code table from SCB's translation key SSIF 2011 -> SSIF 2025.

SCB publishes no separate code list; the key contains every SSIF 2025 code
(levels 1, 3 and 5 digits) with its Swedish name.

Usage:
    python src/00_ssif.py [path to nyckel_ssif2011_ssif2025.xlsx]
Without a path, the file is downloaded from SCB.
Output: config/ssif2025.csv (kod, niva, namn), config/ssif2011_till_2025.csv
"""
import io
import re
import sys
from pathlib import Path

import pandas as pd
import requests

PROJEKT = Path(__file__).resolve().parents[1]
URL = "https://www.scb.se/contentassets/10054f2ef27c437884e8cde0d38b9cc4/nyckel_ssif2011_ssif2025.xlsx"


def kod(v):
    if pd.isna(v):
        return None
    return str(int(v)) if isinstance(v, float) else str(v).strip()


def main():
    kalla = sys.argv[1] if len(sys.argv) > 1 else io.BytesIO(requests.get(URL, timeout=60).content)
    df = pd.read_excel(kalla, sheet_name="Nyckel SSIF2011-SSIF25", dtype=str)
    df.columns = ["ssif2025", "namn2025", "ssif2011", "namn2011", "forandring", "kommentar"]
    df["ssif2025"] = df.ssif2025.map(kod)
    df["ssif2011"] = df.ssif2011.map(kod)

    # Remove explanatory notes such as "(Statistik med medicinska aspekter under 30118 ...)"
    namn = df.namn2025.str.replace(r"\s*\([^)]*\bunder\b[^)]*\)", "", regex=True).str.strip()
    tabell = (pd.DataFrame({"kod": df.ssif2025, "namn": namn}).dropna(subset=["kod"])
              .drop_duplicates("kod").sort_values("kod"))
    tabell.insert(1, "niva", tabell.kod.str.len())
    assert set(tabell.niva) == {1, 3, 5}, "unexpected code lengths"
    tabell.to_csv(PROJEKT / "config" / "ssif2025.csv", index=False)
    df[["ssif2011", "ssif2025", "forandring"]].dropna(subset=["ssif2011"]).to_csv(
        PROJEKT / "config" / "ssif2011_till_2025.csv", index=False)
    print(tabell.niva.value_counts().sort_index().to_string())


if __name__ == "__main__":
    main()
