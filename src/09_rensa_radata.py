"""Remove older full fetches from ../anslag-privat/raw/, keeping the latest KEEP fetch dates.

Each run of 01_hamta.py writes a new set of files with the fetch date in the name, and the database
is built from the latest file per period, so older sets are only needed to go back one version.
Sample files and the funded-activities cache are left alone. Without --ta-bort it only lists
what would be removed."""
import argparse
import re
from collections import defaultdict
from pathlib import Path

RAW = Path(__file__).resolve().parents[2] / "anslag-privat" / "raw"
FILNAMN = re.compile(r"^(\d{4}-\d{2}-\d{2})_([A-Z]+)_full_[\d-]+\.jsonl$")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--behall", type=int, default=2, help="number of fetch dates to keep (default 2)")
    ap.add_argument("--ta-bort", action="store_true", help="actually delete (default: only list)")
    args = ap.parse_args()
    per_datum = defaultdict(list)
    for f in RAW.glob("*.jsonl"):
        m = FILNAMN.match(f.name)
        if m:
            per_datum[m.group(1)].append(f)
    datum = sorted(per_datum)
    gamla = datum[:-args.behall] if len(datum) > args.behall else []
    print(f"Fetch dates: {', '.join(datum) or 'none'}. Keeping: {', '.join(datum[-args.behall:])}")
    filer = [f for d in gamla for f in per_datum[d]]
    if not filer:
        print("Nothing to remove.")
        return
    mb = sum(f.stat().st_size for f in filer) / 1e6
    if not args.ta_bort:
        print(f"Would remove {len(filer)} files ({mb:.0f} MB) from {', '.join(gamla)}. Run with --ta-bort to delete.")
        return
    for f in filer:
        f.unlink()
    print(f"Removed {len(filer)} files ({mb:.0f} MB) from {', '.join(gamla)}.")


if __name__ == "__main__":
    main()
