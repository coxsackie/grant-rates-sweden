# Research funding applications in Sweden: grant rates by research area

A local, reproducible database of **all applications, granted and rejected**, to four Swedish research funders from 2016 onwards:

| Funder | Full name |
|---|---|
| VR | Vetenskapsrådet (Swedish Research Council) |
| Forte | Swedish Research Council for Health, Working Life and Welfare |
| Formas | Swedish Research Council for Sustainable Development |
| Vinnova | Sweden's Innovation Agency |

The main contribution is the **grant rate per research area** (SSIF, the Swedish standard for classifying research subjects), per funder and over time, which is not published anywhere today. The project also looks at the role of universities and at the gender of the main applicant.

## Dashboard and updates

The results are shown in a bilingual dashboard (Swedish and English), published in two places with the same content:

- GitHub Pages: <https://coxsackie.github.io/grant-rates-sweden-site/>, built by `web/bygg_pages.py` and published by `web/publicera_pages.sh`. This version counts visits anonymously with GoatCounter, which uses no cookies and stores no IP addresses.
- Claude artifact: <https://claude.ai/artifact/Jbfztwf5UC1BDVgve3Z2Gp>.

The data and the dashboard are updated **twice a year, in January and July**. See [docs/update_routine.md](docs/update_routine.md).

## Data source

All data come from the open APIs of GDP (*Gemensamma dataprojektet*, a shared open data standard used by the four funders, version 2.0). Specification: <https://github.com/Gemensamma-data-projektet-GDP/Dokumentation>. You need your own free API keys from <https://gdphub.se>.

**The row-level data are never published.** This repository contains code, documentation and aggregated results. Anyone can recreate the database with their own keys; see [docs/reproduce.md](docs/reproduce.md). The method is described in [docs/method.md](docs/method.md); every technical step needed to replicate the results is in [docs/technical.md](docs/technical.md), and the metadata for every variable in [docs/codebook.md](docs/codebook.md).

To rerun everything: `pip install -r requirements.txt`, put your keys in `../anslag-privat/.env`, then `./run_all.sh`. For the regular update, which also runs the tests, use `./update.sh`.

## Companion project

Identifying AI-related applications from titles and keywords, validated against abstracts, is a separate project in `../anslag-ai/` that builds on this project's database.

## Privacy rules

- No personal data are stored, except the gender of the main applicant.
- The application's reference number (*diarienummer*) is stored in the local database only, never in published results. Tables are joined on a random UUID. Because the reference number can be traced back to the applicant through the API, the local database counts as pseudonymised personal data under the GDPR (EU General Data Protection Regulation).
- Organisation numbers are only stored for universities and public bodies. For organisation types that may be private persons (sole traders, "non-profit associations, foundations, natural persons etc.") neither name nor number is stored.
- Published tables suppress cells with fewer than 5 applications.

All removal happens in memory, before anything is written to disk. `src/03_kontroller.py` verifies this after every build.

## Pipeline

| Step | Script | Output |
|---|---|---|
| 0 | `src/00_ssif.py` | SSIF 2025 code table from SCB (`config/ssif2025.csv`) |
| 1 | `src/01_hamta.py` | cleaned JSON lines in `../anslag-privat/raw/` |
| 1b | `src/01b_rakna_status.py` | exact counts per funder, year and status (`checks/antal_per_status.csv`) |
| 2 | `src/02_bygg_databas.py` | DuckDB database `../anslag-privat/db/anslag.duckdb` |
| 3 | `src/03_kontroller.py` | checks (counts only) |
| 4 | `src/04_analys.py`, `src/04b_konsskillnader.py`, `src/04c_belopp_och_typer.py` | `results/*.csv`, `results/figures/*.png` |
| 5 | `src/05_exportera.py` | aggregated files for the dashboard, `results/dashboard/` |
| 6 | `src/06_kodbok.py` | `docs/codebook.md`, `results/dashboard/codebook.csv` |

## Known limitations

- Decision year 2016 is incomplete; complete years are 2017 onwards.
- Withdrawn applications, applications rejected on formal grounds and declined grants are not in the APIs, so counts are slightly lower than the funders' own statistics.
- Research subjects are self-reported by applicants (up to three). Codes still in SSIF 2011 are recoded to SSIF 2025 with SCB's translation key. When a 2011 subject was split across several 2025 subjects, the 5-digit code is left empty and only the area and, where unambiguous, the group are kept. If one of the new subjects lies in the original group, that group is used (for example, 30302 public health, global health, social medicine and epidemiology → group 303).
- Vinnova does not report `bidragsform` (grant type); Vinnova's programmes are stored instead.

## Authorship and how this was made

**Fotis Papadopoulos** (professor of health informatics, Linnaeus University) had the idea for the project and is responsible for it. He set the research questions, the rules for data and privacy, the method choices and what is published. Two examples are counting Vinnova's research subjects fractionally and suppressing cells with fewer than 5 applications.

**The code, documentation and dashboard were written by Claude**, an AI assistant made by Anthropic, under his direction. Claude also proposed solutions and found problems in the data, for example that Vinnova's API returns research subjects in a different order from day to day. Every proposal was decided on by the project owner.

The results are checked in three ways:

- Totals are compared with the funders' own published statistics.
- `src/03_kontroller.py` runs after every build and checks counts, privacy rules and suppression.
- Automated tests in `tests/` check that the results are internally consistent.

Every commit in the history is marked with Claude as co-author.

## Licence and how to cite

- **Code and documentation** are under the [MIT License](LICENSE). You may use, change and share them freely, including commercially, as long as the copyright notice is kept.
- **The aggregated results** in `results/` (tables, figures and the dashboard data) are dedicated to the public domain under [CC0 1.0](results/LICENSE). You may use them for any purpose without asking.

The results are derived from the funders' open data via the GDP APIs. CC0 covers this project's own work, not the funders' source data.

Citation is not required, but it is appreciated:

> Papadopoulos, F. (2026). *Research funding applications in Sweden: grant rates by research area* (version 1.5). https://github.com/coxsackie/grant-rates-sweden

## Status

Version 1.5: all 142,767 applications with a decision from 2016 to 7 December 2026 (fetched 7 December 2026) checked, with a bilingual dashboard in six tabs (Overview, Grant rates, The money, Competition, University, About the data). See [CHANGELOG.md](CHANGELOG.md).
