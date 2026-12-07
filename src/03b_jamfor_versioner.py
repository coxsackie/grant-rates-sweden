"""Step 3b: compare this data version with the previous one.

Writes an aggregated snapshot per funder and decision year (decided, granted, granted amount) to
checks/versioner/<fetch date>.csv and compares it with the latest earlier snapshot. Decisions keep
being registered for some weeks after a decision date, and payments are updated every year, so the
most recent year is expected to change; older years should be nearly stable. The script warns when
an older year changes by more than 1 % (or more than 20 applications), or loses applications.
Only counts and sums are saved, nothing at row level."""
import sys
from pathlib import Path

import duckdb
import pandas as pd

PROJEKT = Path(__file__).resolve().parents[1]
DB = PROJEKT.parent / "anslag-privat" / "db" / "anslag.duckdb"
MAPP = PROJEKT / "checks" / "versioner"
GRANS_ANDEL, GRANS_ANTAL = 0.01, 20


def main():
    con = duckdb.connect(str(DB), read_only=True)
    hamtad = con.execute("SELECT max(datum) FROM korning WHERE typ = 'full'").fetchone()[0].isoformat()
    ny = con.execute("""
        SELECT finansiar, beslutsar AS ar, count(*) AS beslutade, count(*) FILTER (status = 'Beviljad') AS beviljade,
               round(sum(beviljat_belopp_totalt) / 1e6, 1) AS beviljat_mkr
        FROM ansokan GROUP BY 1, 2 ORDER BY 1, 2""").df()
    con.close()
    MAPP.mkdir(parents=True, exist_ok=True)
    ny.to_csv(MAPP / f"{hamtad}.csv", index=False)
    tidigare = sorted(f for f in MAPP.glob("*.csv") if f.stem < hamtad)
    if not tidigare:
        print(f"Snapshot {hamtad} saved. No earlier version to compare with.")
        return 0
    gammal = pd.read_csv(tidigare[-1])
    print(f"Comparing {hamtad} with {tidigare[-1].stem}\n")
    m = ny.merge(gammal, on=["finansiar", "ar"], how="outer", suffixes=("", "_fore")).fillna(0)
    for k in ("beslutade", "beviljade", "beviljat_mkr"):
        m[f"d_{k}"] = m[k] - m[f"{k}_fore"]
    andrade = m[(m.d_beslutade != 0) | (m.d_beviljade != 0) | (m.d_beviljat_mkr.abs() >= 0.1)]
    with pd.option_context("display.width", 200, "display.max_rows", 200):
        print(andrade[["finansiar", "ar", "beslutade_fore", "beslutade", "d_beslutade", "d_beviljade", "d_beviljat_mkr"]]
              .astype({"beslutade_fore": int, "beslutade": int, "d_beslutade": int, "d_beviljade": int}).to_string(index=False))
    # Older years: before the year of the previous fetch
    gammalt_ar = int(tidigare[-1].stem[:4])
    aldre = m[m.ar < gammalt_ar]
    stora = aldre[(aldre.d_beslutade.abs() > GRANS_ANTAL) | (aldre.d_beslutade.abs() > GRANS_ANDEL * aldre.beslutade_fore)
                  | (aldre.d_beslutade < 0) & (aldre.d_beslutade.abs() > 5)]
    print(f"\nTotal: {int(m.beslutade_fore.sum())} -> {int(m.beslutade.sum())} decided "
          f"({int(m.d_beslutade.sum()):+d}), {int(m.d_beviljade.sum()):+d} granted")
    if len(stora):
        print("\nWARNING: older years changed more than expected; look into this before publishing:")
        print(stora[["finansiar", "ar", "beslutade_fore", "beslutade", "d_beslutade"]].to_string(index=False))
        return 1
    print("OK   older years are stable (changes within 1 % / 20 applications)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
