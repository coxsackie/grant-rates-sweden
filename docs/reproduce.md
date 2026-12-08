# How to recreate the data

1. **Get API keys.** Register at <https://gdphub.se> and subscribe to the GDP APIs of VR, Forte, Formas and Vinnova. Use the primary key for each.

2. **Create the private folder** next to the project folder (it must never be inside the repository):

   ```
   anslag-analys/      this repository
   anslag-privat/
     .env              VR=..., FORTE=..., FORMAS=..., VINNOVA=...
     raw/  db/  exports/
   ```

3. **Install** (Python 3.9 or later):

   ```bash
   python3 -m venv .venv
   .venv/bin/pip install requests duckdb pandas pyarrow openpyxl python-dotenv matplotlib
   ```

4. **Fetch.** One funder at a time; the VR server returns errors on parallel calls.

   ```bash
   # random sample, 50 per year
   .venv/bin/python src/01_hamta.py --finansiar VR --fran 2016 --till 2026 --sample 50
   # everything, month by month
   .venv/bin/python src/01_hamta.py --finansiar VR --fran 2016 --till 2026
   # exact counts per status (fast)
   .venv/bin/python src/01b_rakna_status.py --fran 2016 --till 2026
   ```

   An interrupted run can simply be restarted: completed periods are skipped.

5. **Build, check, analyse.**

   ```bash
   .venv/bin/python src/00_ssif.py      # once: SSIF 2025 code table from SCB
   .venv/bin/python src/02_bygg_databas.py
   .venv/bin/python src/03_kontroller.py
   .venv/bin/python src/04_analys.py
   ```

## Regular updates

Funders register most decisions in October and November (VR about 90 %, Formas about 70 %, Forte about 60 %), with smaller rounds in March to June. Decisions are often registered some weeks after the decision date, and payments are updated every year. Two updates a year are therefore enough:

- **mid-January:** catches the autumn decisions, including late registrations. This is the main update.
- **early July:** catches the spring decisions.

An update is one command, which fetches everything from 2016 again (about 40 minutes), so corrections to older records are included:

```bash
./run_all.sh
```

Then look at the output of `src/03b_jamfor_versioner.py`. It compares the new data with the previous fetch, per funder and decision year. The latest year is expected to grow; if an older year changed by more than 1 % or lost applications, find out why before publishing. All dates, years and shares in the dashboard's text come from `results/dashboard/facts.csv`, so the page needs no hand edits. The latest full year is the year before the fetch. Check the local test page (`web/build/test.html`, see below), then publish the files in `results/dashboard/` and `web/page/`. Older raw files are removed automatically; the two latest fetches are kept.

To view the test page:

```bash
cd web/build && python3 -m http.server 8799   # then open http://127.0.0.1:8799/test.html
```

## API notes (verified 2026-10-30)

- Authentication header: `Authorization: <key>` (not `Ocp-Apim-Subscription-Key`).
- Paging with `limit` (max 1000 works) and `offset`; total count in the response header `x-totalrecords`.
- Granted amounts per year and receiving organisation come from `/finansieradeaktiviteter`, matched on the reference number. Sample runs query one reference number at a time; full runs load all funded activities for the funder first (about 1000 per call).
- The string "Ej öppna data" ("not open data") means withheld and is stored as missing.
- Vinnova's API also contains decisions from 2010 onwards (2010 looks incomplete); VR, Forte and Formas start in 2016. This project uses 2016 onwards.
