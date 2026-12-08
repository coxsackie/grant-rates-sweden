# Technical method and replication guide

This document describes every step from the API to the published results, so that anyone can recreate the data and reproduce the results. The plain-language method is in [method.md](method.md), and the metadata for every variable in [codebook.md](codebook.md).

## 1. Environment and how to run

| Item | Value |
|---|---|
| Python | 3.9.6 (macOS); any 3.9+ should work |
| Packages | pinned in `requirements.txt` (duckdb 1.4.5, pandas 2.3.3, statsmodels 0.14.6, scipy 1.13.1, numpy 2.0.2, matplotlib 3.9.4, requests 2.32.5, python-dotenv 1.2.1, pyarrow 21.0.0, openpyxl 3.1.5) |
| API keys | one primary key per funder from <https://gdphub.se>, in `../anslag-privat/.env` as `VR=`, `FORTE=`, `FORMAS=`, `VINNOVA=` |
| Folder layout | `anslag-analys/` (this repository) next to `anslag-privat/` (`.env`, `raw/`, `db/`; never in Git) |

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./run_all.sh              # everything, about 40 minutes of fetching
./run_all.sh --no-fetch   # rebuild and analyse from raw files already fetched
```

`run_all.sh` runs the scripts in this order:

| Step | Script | Reads | Writes |
|---|---|---|---|
| 0 | `src/00_ssif.py` | SCB translation key (downloaded) | `config/ssif2025.csv`, `config/ssif2011_till_2025.csv` |
| 0 | `src/00_kpi.py` | SCB price index API | `config/kpi.csv` |
| 1 | `src/01_hamta.py` | GDP APIs | `raw/*.jsonl`, `checks/korning_log.csv` |
| 1b | `src/01b_rakna_status.py` | GDP APIs (counts only) | `checks/antal_per_status.csv` |
| 2 | `src/02_bygg_databas.py` | `raw/`, `config/` | `db/anslag.duckdb` |
| 3 | `src/03_kontroller.py` | database, `raw/`, `results/` | printed report; exit code 1 on failure |
| 3c | `src/03c_andringar_per_ar.py` | the two latest raw fetches | `checks/andringar/*.csv`: changed fields per funder and decision year (counts only) |
| 3b | `src/03b_jamfor_versioner.py` | database, `checks/versioner/` | snapshot per funder and year; report of changes since the previous fetch; exit code 1 if older years changed more than 1 % |
| 4 | `src/04_analys.py` | database, `checks/antal_per_status.csv` | `results/*.csv`, figures 01–06, 09–10 |
| 4b | `src/04b_konsskillnader.py` | database | sex-difference tables, figures 07–08 |
| 4c | `src/04c_belopp_och_typer.py` | database, `config/kpi.csv` | funds, grant types, interdisciplinarity, calls; figures 11–18 |
| 5 | `src/05_exportera.py` | database, `results/` | `results/dashboard/*.csv` |
| 6 | `src/06_kodbok.py` | database, `results/` | `docs/codebook.md`, `results/dashboard/codebook.csv` |
| – | `web/bygg_testsida.py` | `web/page/`, `results/dashboard/` | `web/build/test.html`, a local test page of the dashboard |
| 9 | `src/09_rensa_radata.py --ta-bort` | `raw/` | removes full fetches older than the two latest |

**Reproducibility.** The analyses are deterministic given the raw files. The APIs change as funders add decisions and correct records, so a new fetch can give slightly different numbers; the raw files carry their fetch date in the name, and `checks/korning_log.csv` records the API's own count and the Git commit for every fetched period. The results in this repository were fetched on **7 December 2026**. `ansokan_id` is a random UUID and differs between builds; nothing depends on it except joins.

## 2. Data source: the GDP APIs (version 2.0)

| Funder | Base URL |
|---|---|
| VR | `https://api.vr.se/gdp_vr` |
| Forte | `https://api.forte.se/gdp_forte` |
| Formas | `https://api.formas.se/gdp_formas` |
| Vinnova | `https://api.vinnova.se/gdp_vinnova` |

Specification: <https://github.com/Gemensamma-data-projektet-GDP/Dokumentation> (`Tekniska specifikationer för API/GDP 2_0.yaml`).

- **Authentication:** header `Authorization: <key>`. (`Ocp-Apim-Subscription-Key` returns 401.)
- **Applications:** `GET /ansokningar?franBeslutDatum=YYYY-MM-DD&tillBeslutDatum=YYYY-MM-DD&limit=1000&offset=N`. The total is in the response header `x-totalrecords`.
- **`tillBeslutDatum` is exclusive**: decisions on that date are not returned (verified 2026-11-02: 113 VR decisions dated 2025-01-31 were missing with `tillBeslutDatum=2025-01-31`). Each period therefore runs from the first day of a month to the first day of the next month. Any overlap is removed on the reference number when the database is built.
- **Granted amounts:** `GET /finansieradeaktiviteter`. A full fetch loads all funded activities of a funder (1,000 per call) and matches them to applications on `diarienummer` in memory. A sample fetch queries `?diarienummer=<number>` per granted application.
- **Rate limits:** VR returns 500/504 on parallel or rapid calls. Calls are sequential, one funder at a time, with 0.4 s between calls and exponential backoff on 429/500/502/503/504 (wait 2, 4, 8, 16, 32 s; 6 attempts).
- **Withheld values:** the string "Ej öppna data" ("not open data") and empty strings are stored as NULL.
- **Coverage (decision years):** VR, Forte and Formas from 2016 (2016 incomplete); Vinnova from 2010. Withdrawn applications, rejections on formal grounds and declined grants are not in the APIs.
- **Resume:** each period is written to a temporary file and renamed when complete; a rerun skips periods whose file exists for the same fetch date.

## 3. Cleaning in memory (before anything is written)

Applied in `src/01_hamta.py`, function `rensa()`:

1. **Persons.** From `personer[]` only `kon` of the person with role `SökandeAnsvarigPerson` (rejected) or `AnsvarigPerson` (granted) is kept, as `sokande_kon`. Values other than `Kvinna`/`Man` (e.g. `Ej angivet`) become NULL. Names, ORCID, employers and co-applicants are discarded.
2. **Abstracts** (`beskrivning`, `beskrivningEng`) are discarded.
3. **Organisations** (`rensa_organisation()`): role, type, county and country code are kept. The organisation number is kept only for types `Universitet och högskolor`, `Offentlig förvaltning`, `Övriga offentliga organisationer`. The name is removed for types `Ideella föreningar, stiftelser, fysiska personer mm` and `Ospecificerad`, and for `Företag` whose number looks like a personal identity number (10 digits after dropping a century prefix, digits 3–4 between 01 and 12; legal entities have ≥ 20 there).
4. **Reference number** (`diarienummer`) is kept, by decision of the project owner (2026-11-02), and is never published.
5. **Granted amounts** are summed per payment year and receiving organisation (the same organisation rule applies).

## 4. Building the database (`src/02_bygg_databas.py`)

- **Files used:** for each (funder, fetch type, period) the file with the latest fetch date. The published results use `--typ full`.
- **Duplicates:** the first row per (funder, `diarienummer`) is kept.
- **Decision date:** the latest `datum` in `beslut[]`; `beslutsar` is its year.
- **Granted amount:** `beviljat_belopp_totalt` = sum of all yearly amounts for the application.
- **Applicant university:** the organisation with role `SökandeKoordinator` (rejected) or `Koordinator` (granted), at most one per application. Canonical name per organisation number (`larosate` table): the name on the most recent decision. For 3,575 Formas applications from 2019 onwards (15.5 % of Formas, 41 % in 2024) the API lists no organisation at all; in the dashboard cube they are `_missing` ("No information"), apart from `_other` (other kinds of applicant organisation). One Vinnova application (2016) lists only a funded organisation of unspecified type.

### 4.1 SSIF recoding (`omkoda()`)

Inputs: `config/ssif2025.csv` (all SSIF 2025 codes and names) and `config/ssif2011_till_2025.csv` (SCB's key, *Översättningsnyckel mellan SSIF 2011 och SSIF 2025*, updated 2024-10-10, <https://www.scb.se/contentassets/10054f2ef27c437884e8cde0d38b9cc4/nyckel_ssif2011_ssif2025.xlsx>).

For each stated code *k*:

1. If *k* is an SSIF 2025 code: `ssif_kod = k`, `ssif_niva3 = k[:3]`, `ssif_niva1 = k[:1]`.
2. Else let *T* = the SSIF 2025 codes of the same length that the key maps *k* to.
   - |*T*| = 1: use that code as in step 1; `omkodad_fran_2011 = true`.
   - Otherwise `ssif_kod = NULL`, `ssif_niva1 = k[:1]`, and `ssif_niva3` = the common group if all of *T* share one group; else `k[:3]` if that group exists in SSIF 2025 and is among the groups of *T* (or *T* is empty); else NULL.

Result on the full data: 8.9 % of subject rows recoded, 5.4 % without a 5-digit code, 0.1 % without a group.

### 4.2 Grant type (`bidragstyp()`)

- Vinnova: `vinnova` (no grant forms in the data).
- Otherwise the grant form name is normalised (remove `[Inaktiv] `, collapse whitespace, remove a trailing year) and looked up in `config/bidragsform_kategori.csv` (category and career stage).
- Category `projekt`: `projekt_oppen` if the call title (whitespace collapsed) matches the funder's pattern in `config/oppna_utlysningar.csv`, else `projekt_riktad`.

  | Funder | Open-call pattern (regular expression) |
  |---|---|
  | VR | `Stora utlysningen` |
  | Forte | `^(Projektbidrag\|Forskningsprojekt)\s*\d{4}\s*$` |
  | Formas | `(Årliga öppna\|öppna utlysning\|^Utforska)` |

- Category `karriar`: `karriar_<stage>` with stage postdok, tidig, mellan or senior.
- Other categories as named: miljo, samverkan, innovation, infrastruktur, kommunikation. All grant forms in the data are mapped (no `okand`).

## 5. Checks (`src/03_kontroller.py`) and tests (`tests/`)

1. Each fetched period has as many applications as `x-totalrecords` (sample: min(N, total)).
2. Each fully fetched funder-year equals the year total in `checks/antal_per_status.csv`.
3. Reasonableness: VR, *Forskningsbidrag Stora utlysningen 2025 (Medicin och hälsa)*, decisions 2025-10-01 to 2025-11-30: 1,607 applications / 232 granted; Forte, *Projektbidrag 2025*: 1,019 / 73.
4. Raw files contain only allowed fields and no person fields; reference numbers cited inside other text (e.g. titles) are reported.
5. Published files (`results/**/*.csv`) contain no reference numbers and no application titles (titles identical to a call name excepted).
6. Share of applications without the main applicant's sex, per funder and year.
7. No organisation numbers outside public bodies, no names or numbers for types that may be private persons, no stored number that looks like a personal identity number.
8. No published dashboard cell rests on fewer than 5 applications, and no published amount on fewer than 5 grants.

The automated tests (`.venv/bin/python -m pytest`, install with `pip install -r requirements-dev.txt`) cover the cleaning and classification functions, the Wilson interval against statsmodels, the internal sums of the database and the cube, agreement with the API's totals, suppression, the odds ratios recomputed by hand, and the dashboard's own JavaScript run in node against Python.

## 6. Statistical methods

Notation: *k* granted of *n* decided; *p* = *k*/*n*; *z* = 1.96.

- **Grant rate** = granted / (granted + rejected). Undecided applications are excluded (none occurred).
- **Wilson 95 % interval:** centre (*p* + *z*²/2*n*)/(1 + *z*²/*n*), half-width *z*·√(*p*(1−*p*)/*n* + *z*²/4*n*²)/(1 + *z*²/*n*).
- **Subject counting.** Each application-subject row gets weight *w*₁ = `amne.vikt_forsta`: 1 for the first subject (`ordning = 1`), else 0, except for Vinnova, where *w*₁ = 1/*m* for every subject because Vinnova's subject order changes between fetches (see `docs/method.md`). Counts by first subject that include Vinnova can therefore have decimals; and fractional weight *w*_f = 1/*m* where *m* = number of stated subjects. Applications without subjects get one row with weight 1 under `_none`. Counts per group or area are sums of weights; the grant rate is Σ*w*·granted / Σ*w*. Wilson intervals use the weighted *n* (an approximation for the fractional count).
- **Difference between two rates** (women − men): Newcombe hybrid score interval (`statsmodels confint_proportions_2indep`, method `newcomb`); test: chi-square on the 2×2 table (`scipy chi2_contingency`, with continuity correction). The per-year dashboard chart uses a Wald interval.
- **Crude odds ratio:** Woolf (log) interval.
- **Within-call odds ratio:** Mantel–Haenszel pooled OR over strata call title × decision year × grant form (`bidragsform`; for Vinnova only call × year), keeping strata with both sexes; Robins–Breslow–Greenland variance; Cochran–Mantel–Haenszel test (`statsmodels StratifiedTable`).
- **Adjusted odds ratio:** binomial GLM with logit link (`statsmodels glm`), granted ~ woman + C(decision year) + C(research area of first subject; for Vinnova the area of all its subjects, or "Several areas") + C(grant type) per funder (Vinnova: programme instead of grant type; categories with < 50 applications folded into "Other"); per research area: granted ~ woman + C(decision year) + C(grant type). Wald interval and p-value.
- **Interdisciplinarity:** classes from the number of stated subjects and the distinct groups and areas among them (see method.md); a subject without a group (a split SSIF 2011 code) counts as a group of its own. Mantel–Haenszel OR for "several areas" vs the rest, strata call × year.
- **Fixed prices:** amount × KPI(2025)/KPI(year), KPI = annual mean of the monthly consumer price index, 1980 = 100 (SCB table PR0101A/KPItotM, item 000004VU, fetched 2026-11-02). Only years with all 12 months are used; later years use the latest full year (2025). The decision year is used for commitments, the payment year for payments (all payment years from 2016, including years after 2026).
- **Typical grant:** median of `beviljat_belopp_totalt` over granted applications with an amount > 0, for open-call project grants (Vinnova: all). Per year of funding: amount / number of distinct payment years.
- **Competition:** a call is one normalised call title in one decision year; applications per grant = decided / granted.
- **Funds per university:** the receiving organisation in `beviljat_belopp` (not the applicant), grouped on organisation number.
- **Expected grant rate (indirect standardisation, `exportera_forvantat()` in `05_exportera.py`):** each decided application gets *p*ᵢ = the grant rate of all decided applications with the same funder, decision year, normalised call title and grant form (`bidragsform`, '-' when missing); the university's own applications are included. For a university (applicant organisation, role `sokande_org`, joined to `larosate` on organisation number) expected grants *E* = Σ*p*ᵢ and observed *O* = number granted; the ratio *O*/*E* is reported per university × funder and per university × year ('*' = all), for cells with at least 20 applications (`results/dashboard/university_expected.csv`). 95 % interval: Byar's approximation to the exact Poisson limits of *O*, divided by *E*: lower *O*(1 − 1/9*O* − *z*/3√*O*)³, upper (*O*+1)(1 − 1/9(*O*+1) + *z*/3√(*O*+1))³. Byar is within 2 % of the exact limits from about 5 observed grants; below that its lower limit is somewhat too low (conservative). The tests recompute *E* for one university independently.
- **Funds against prices (dashboard, The money):** funds committed per decision year in current prices, summed over the selected funders, and the price index, both as three-year moving averages (the value for year *t* is the mean of *t*−2, *t*−1, *t*) and indexed to 2017–2019 = 100. The moving average smooths out large calls that run only some years. The headline compares 2023–2025 with 2017–2019 as (funds index / price index) − 1.

## 7. Publication and suppression

- Only aggregated files are published (`results/`, `results/dashboard/`). The database and raw files stay in `../anslag-privat/`.
- Cells with fewer than 5 decided applications are removed or blanked. Amounts and medians are blanked when they rest on fewer than 5 grants, so no single grant's amount can be read off. `src/03_kontroller.py` and the tests check both rules on every published dashboard file.
- The dashboard cube (`results/dashboard/cube.csv`) is built with `GROUP BY CUBE(funder, year, university, sex), ROLLUP(area, group)`, '*' marking "all", so each filter setting is one row and no aggregation happens in the browser.
- **Known limitation:** there is no secondary suppression, so a removed small cell can sometimes be worked out by subtracting published cells from a total.

## 8. Known limitations

- Formas lists no organisation for 15.5 % of its applications (from 2019), and the same 936 granted ones lack amounts. They cannot be attributed to a university; their grant rate (26 %) is higher than for other Formas applications (17 %).
- In the per-group table `results/grant_rate_ssif3.csv`, the 0.1 % of subject rows without a group are left out, so those applications' fractional weights sum to less than one there (the dashboard cube keeps them under `_none`).

- Formas: 22 % of grants (936 of 4,184, from 2019, mostly innovation and utilisation projects) have a funded-activity record without amounts; Vinnova 1.8 %. Formas funds are underestimated; grant rates are not affected.
- Payments per calendar year lack grants decided before 2016, so the years up to about 2019 are too low.
- VR's *Bidrag till excellenscenter 2026* shows 0 granted of 127; probably a first stage, not a final outcome.
- Research subjects are self-reported; Forte's form leads to nearly one subject per application.
- The grant-type and open-call rules are based on names and may need updating when funders rename calls or forms.
