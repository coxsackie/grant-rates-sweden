"""Step 0: consumer price index (KPI, 1980=100) from Statistics Sweden, as annual averages.

Used to express granted amounts in fixed prices. Years without a full set of months
(the current year) use the average of the months published so far.

Usage:
    python src/00_kpi.py
Output: config/kpi.csv (ar, kpi, manader)
"""
import warnings
from pathlib import Path

warnings.filterwarnings("ignore", message=".*OpenSSL.*")
import pandas as pd  # noqa: E402
import requests  # noqa: E402

PROJEKT = Path(__file__).resolve().parents[1]
URL = "https://api.scb.se/OV0104/v1/doris/sv/ssd/PR/PR0101/PR0101A/KPItotM"
FRAGA = {"query": [{"code": "ContentsCode", "selection": {"filter": "item", "values": ["000004VU"]}}],
         "response": {"format": "json"}}


def main():
    svar = requests.post(URL, json=FRAGA, timeout=60)
    svar.raise_for_status()
    rader = [(d["key"][0], float(d["values"][0])) for d in svar.json()["data"] if d["values"][0] not in ("..", "")]
    df = pd.DataFrame(rader, columns=["manad", "kpi"])
    df["ar"] = df.manad.str[:4].astype(int)
    ar = df[df.ar >= 2010].groupby("ar").agg(kpi=("kpi", "mean"), manader=("kpi", "size")).round(2).reset_index()
    ar.to_csv(PROJEKT / "config" / "kpi.csv", index=False)
    print(ar.tail(12).to_string(index=False))


if __name__ == "__main__":
    main()
