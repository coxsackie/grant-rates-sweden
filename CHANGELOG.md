# Changelog

## 0.1 – 2026-10-30

- Project set up: folder structure, virtual environment, local Git, `.gitignore` that keeps keys and row-level data out of Git.
- `src/01_hamta.py` fetches applications from the GDP APIs, one funder at a time, with pauses, exponential backoff and resume after interruption. Personal data, reference numbers, abstracts and protected organisation details are removed in memory before anything is saved. Only the gender of the main applicant is kept.
- Organisation rule in practice: organisation numbers are kept for "Universitet och högskolor", "Offentlig förvaltning" and "Övriga offentliga organisationer". For "Ideella föreningar, stiftelser, fysiska personer mm" and "Ospecificerad", neither name nor number is kept. For "Företag", the name is kept but not the number, except when the number looks like a personal identity number (a sole trader); then the name is also removed.
- `src/01b_rakna_status.py` counts all applications per funder, year and status using only the API's total-count header.
- `src/02_bygg_databas.py` builds the DuckDB database (tables `ansokan`, `amne`, `organisation`, `beviljat_belopp`, `nyckelord`, `program`, `korning`). The data model is a proposal awaiting approval.
- `src/03_kontroller.py` checks counts, privacy rules and missing gender.
- `src/04_analys.py` makes the first figures.
- First data: a random sample of 50 applications per funder and decision year, 2016–2026 (10 random blocks of 5 per year). Sample figures are indicative only.
- Fixed: sample blocks near the end of a year could return fewer than 5 applications (Forte 2018 gave 47). Block starts now stop one block before the end.
- First figures in `results/figures/`: figures 01–02 use exact counts for all applications; figures 03–06 use the sample and are indicative only.

## 0.2 – 2026-11-02

- **Rule change (decided by the project owner):** the application's reference number (*diarienummer*) is now stored in the local database, in the field `diarienummer` only. The local database therefore counts as pseudonymised personal data. Reference numbers are never published. The checks now verify that the reference-number pattern appears in no other field.
- Granted amounts are stored per year **and receiving organisation** (`beviljat_belopp.organisation`), so funds per university are exact even when a grant is shared.
- Full fetches load all funded activities for the funder in bulk instead of one call per granted application.
- New `src/00_ssif.py`: SSIF 2025 code table built from SCB's translation key SSIF 2011–2025 (SCB publishes no separate code list). Subjects are recoded to SSIF 2025; the original code and name are kept. About 12 % of subjects in the sample were SSIF 2011 codes.
- Data model changes: `beslutsdatum` is a date; `sokt_belopp_valuta` added; the funder's own categorisation is a separate table `kategori_finansiar` (one row per category); `amne` has official names at all three levels.
- The fetch log records funded activities that were found but had no amounts (`fa_utan_belopp`).
- Vinnova's API holds decisions from 2010; VR, Forte and Formas from 2016.
- **Bug fix:** the API treats `tillBeslutDatum` as exclusive, so decisions on the last day of a period were left out (113 VR applications decided on 31 January 2025). Periods now end on the first day of the next period, and overlaps are removed on the reference number. The earlier sample also missed decisions made on 31 December.
- New check: every fully fetched year must match the year total from the API. VR 2025: 7,345 of 7,345.
- Reasonableness check: VR's large call 2025 (medicine and health) gives exactly 1,607 applications / 232 granted for decisions in October–November 2025. Ten more were granted in December 2025 (1,617 / 242 in total).

## 0.3 – 2026-11-02

- **Full fetch:** all applications with a decision 2016 to October 2026 from all four funders, 140,175 applications. Every funder and year matches the API's year total (44 of 44). Both reasonableness checks match exactly (VR's large call 2025 in medicine and health: 1,607 / 232 for decisions in October–November; Forte's project grants 2025: 1,019 / 73).
- Checks changed: reference numbers that funders or applicants cite inside titles (e.g. "continuation of 2015-03059") are reported as information, not as errors. New check: no reference numbers or application titles in the published files in `results/`.
- Known gap: 22 % of Formas grants (936 of 4,184, from 2019 onwards, mostly innovation and utilisation projects) have a funded-activity record without amounts. 1.8 % of Vinnova grants have the same problem.
- Figures 03–06 now use all applications instead of the sample.

## 0.4 – 2026-11-02

- New `src/04b_konsskillnader.py`: statistical comparison of grant rates between women and men per funder. It gives three odds ratios: crude, within the same call (Mantel–Haenszel, stratified by call × year), and adjusted (logistic regression with year, research area and grant form). It also gives the crude difference per year and the within-call odds ratio per research area.
- New table `larosate` in the database: one name per university organisation number (names vary in spelling over time, e.g. "Malmö Högskola" / "Malmö universitet"). University figures now group on organisation number.
- New figures: 07 sex differences (odds ratios), 08 sex difference per year, 09 where each university's funding comes from, 10 grant rate per SSIF subject group (first subject and fractional count).

## 0.5 – 2026-11-02

- New `src/05_exportera.py`: publishable aggregate files for the dashboard in `results/dashboard/`: a cube of every combination of funder × decision year × applicant university × sex × research area × subject group ('*' = all), counted both by first subject and fractionally; granted funds per university, funder and year; the sex-difference odds ratios; Swedish and English SSIF names (`config/ssif2025_en.csv`, English names based on the OECD fields of research). Cells under 5 applications (or 5 grants) are removed.
- Bilingual dashboard (Swedish/English) published as a private claude.ai artifact, built on these files only: overview, compare, trends, university profile, sex differences and a method note.
- Known limitation: removed small cells can sometimes be worked out by subtracting other published cells from a total (no secondary suppression yet).

## 0.6 – 2026-11-02

- New `src/00_kpi.py`: consumer price index (KPI, 1980=100) from Statistics Sweden as annual averages (`config/kpi.csv`), for fixed 2025 prices. 2026 uses the 2025 index.
- New grant-type classification in the database (`ansokan.bidragstyp`, `ansokan.karriarfas`), with rules in `config/bidragsform_kategori.csv` and `config/oppna_utlysningar.csv`: project grants in the open call vs targeted calls, career grants by stage (postdoc, early, mid, senior), research environments, networks/conferences, innovation, infrastructure, communication, and Vinnova programmes.
- New `src/04c_belopp_och_typer.py`: granted funds per decision year and per payment year in current and fixed prices; size of open-call project grants per grant and per funding year; grant rate, size, share of funds and sex differences per grant type; interdisciplinarity (subjects across groups or areas) with a within-call odds ratio; competition per call and applications per grant. Figures 11–18.

## 0.7 – 2026-11-02

- Dashboard: four new tabs (Funds, Grant types, Interdisciplinarity, Competition) with a searchable, sortable table of all calls, and a method note on grant types and fixed prices. New export files `funds_time.csv`, `grant_types.csv`, `interdisciplinarity.csv` and `calls.csv` in `results/dashboard/`.
- Dashboard: the Trends tab now works on its own. You choose what to follow (funders, areas, sex, universities, subject groups), a default set is shown at once, and groups are added from a list or removed with ×. Clicking a row under Compare still adds it.

## 0.8 – 2026-11-02

- Sex differences: the within-call comparison is now stratified by call × decision year × grant form (one call, such as VR's large call, holds several grant forms). The adjusted model uses grant type (`bidragstyp`) instead of `stodform`. New per research area: an adjusted odds ratio (logistic regression on decision year and grant type) beside the within-call one. The results changed only marginally.

## 0.9 – 2026-11-02

- Method text clarified, in the dashboard (both languages) and in a new `docs/method.md`: how subject groups and research areas follow from the SSIF code, how SSIF 2011 codes are translated, the two counting methods with a worked example, and the four classes of subject breadth.

## 1.0 – 2026-11-02

- Replication package: `requirements.txt` with pinned package versions, `run_all.sh` that runs the whole chain (with `--no-fetch` to rebuild from existing raw files), `docs/technical.md` with every technical step, rule and statistical method, and `src/06_kodbok.py` that generates `docs/codebook.md` (all database tables and published files, with types and fill rates) and stops if any column lacks a description.
- Result files are now written in a fixed row order, so two runs on the same raw files give byte-identical files. A full rerun without fetching reproduced every result value.
- The privacy check now also covers files in `results/dashboard/`.
- Dashboard: new tab Technical method, with the chain, the fetching rules, derived variables, statistics and the codebook of the page's data files in Swedish and English.

## 1.1 – 2026-11-02

- **Rule change (decided by the project owner):** abstracts of granted applications are fetched (`src/07_hamta_sammanfattningar.py`) and stored locally in `../anslag-privat/raw/sammanfattningar/`, only to validate topic identification. They are never published. Rejected applications have no abstracts in the APIs.
- New AI term list `config/ai_termer.csv` (15 strong and 4 weak term groups, Swedish and English, with word boundaries and exclusions) and `src/08_ai_identifiering.py`, which compares AI signals in titles, keywords, SSIF subject and call title with AI terms in the abstracts of all 32,937 granted applications. Results in `results/ai_validation*.csv` and `results/ai_missed_terms.csv`.
- First result: title and keywords find about half of the granted applications whose abstract uses strong AI terms (47 % with at least one mention, 51 % with at least two); adding the SSIF subject and AI calls raises this to 53–57 %. A reading of 20 missed abstracts suggests most of them use AI as a tool in another field.
- AI term list: added the abbreviations ML (standalone), GenAI and GAN, and a medium tier for AI inside a project name (SecureAI, StorAIge), reported separately.
- AI validation: the SSIF signal no longer uses SSIF 2025 subject 10210 Artificial intelligence, which exists only from decision year 2025 and would make trends incomparable; only SSIF 2011 subjects 10207/10208 remain. New categories: title + keywords + SSIF (without AI calls), and each with the medium tier added.
- AI validation: research subjects (SSIF) removed from the signals altogether, since neither the SSIF 2025 nor the SSIF 2011 AI-related subjects are comparable over time. Signals are now title, keywords, AI call and the medium tier.

## 1.2 – 2026-11-02

- The AI work (abstract fetching, AI term list, validation) is moved to a separate project, `../anslag-ai/`, with its own Git repository and private folder `../anslag-ai-privat/`. Removed here: `src/07_hamta_sammanfattningar.py`, `src/08_ai_identifiering.py`, `config/ai_termer.csv` and `results/ai_*.csv`. Abstracts are no longer stored in this project's private folder. The AI project reads this project's database.

## 1.1 – 2026-12-07

Review: 66 automated tests (`tests/`, run with `.venv/bin/python -m pytest`) and an independent review that recomputed the key figures directly from the database. All headline numbers matched (grant rates per funder and year, the cube, subject groups, the odds ratios with an own Mantel–Haenszel implementation, fixed prices, SSIF recoding of all 255,923 subject rows, grant types of all 140,175 applications). Fixed:

- **Amounts on fewer than 5 grants were published.** Granted amounts and medians are now blanked when they rest on fewer than 5 grants, in the cube, the grant-type file, the calls files, the university funds table and the grant-size table, as the documentation promised. `03_kontroller.py` and the tests now check this.
- **Formas applications without any organisation.** For 3,575 Formas applications (15.5 %, from 2019) the API lists no organisation. They were counted as "other organisations"; they now have their own category `_missing` ("No information") and the documentation says so.
- Subjects without a group (split SSIF 2011 codes) now count as a group of their own in the breadth classes, so 50 applications with two subjects are no longer classed "one subject".
- The dashboard's interdisciplinarity view uses exact totals (new '*' rows) instead of sums of possibly suppressed classes.
- Fixed prices use only full years of the price index, and payments after 2030 are no longer dropped.
- The competition classes are left-closed (a call at exactly 10 % is "10–20 %").
- Fetching no longer retries hopeless 401/403/404 responses.
- `02_bygg_databas.py` builds from full fetches by default.
- Small fixes to rounding in `grant_rate_ssif3.csv`, a stale docstring and the data model in the local working notes.

## 1.3 – 2026-12-07

Dashboard rebuilt in six tabs instead of eleven, so each question is answered in one place: Overview, Grant rates, The money, Competition, University and About the data.

- **Overview:** five key findings in plain words, each with a button to the tab that shows it, small grant-rate charts per funder, and applications per year for the chosen filters.
- **Grant rates:** one chart for all comparisons (funder, area, subject group, university, sex, grant type, subject breadth), as a ranking or over time. The sex analysis is gathered here, with a short explanation of why the crude and within-call figures differ.
- **The money:** funds against prices as three-year moving averages (single years jumped with large calls), funds per decision year and per payment year, typical grant size, and where the money goes.
- **Competition:** applications per grant, calls by size and grant rate, and a searchable table of all calls.
- **University (new analysis):** expected grant rate by indirect standardisation. Each application gets the grant rate of everyone in the same call, year and grant form; the ratio of actual to expected grants shows whether a university is granted more or less often than others in the same calls. New file `results/dashboard/university_expected.csv`; method in `docs/method.md` and `docs/technical.md`.
- `funds_time.csv` now also holds the price index (`matt = 'kpi'`), used for the inflation chart.
- The page is published as separate files (style sheet and eight scripts) because it outgrew the size limit for one file.
- 8 new tests: the Byar interval against exact Poisson limits, internal consistency of `university_expected.csv`, and an independent recomputation of expected grants for one university. 74 tests pass.

## 1.4 – 2026-12-07

- **New data:** fetched again on 7 December 2026. 142,823 decided applications (+2,648 since 2 November, all decided in 2026: VR +1,386, Vinnova +922, Formas +195, Forte +149). Older years are unchanged in count, apart from 1–2 removed applications at VR and Formas.
- **Regular updates:** the dashboard's dates, years and shares now come from `results/dashboard/meta.csv`, so an update needs no hand edits. `src/03b_jamfor_versioner.py` compares each fetch with the previous one per funder and year and warns if older years change. `src/03c_andringar_per_ar.py` counts which fields changed, per decision year, to decide how far back a quick update must go. `src/09_rensa_radata.py` keeps the two latest fetches. See "Regular updates" in `docs/reproduce.md`.
- The dashboard's source is now in `web/page/`, with a local test page (`web/bygg_testsida.py`). An anonymous visitor counter (GoatCounter, no cookies) is prepared in `web/goatcounter.html` for the standalone GitHub version.
- **Found:** Vinnova returns the research subjects of an application in a different order from one fetch to the next (13,005 of 18,402 Vinnova applications with several subjects changed order between 2 November and 7 December; at the other funders 31 in all). For Vinnova the "first subject" is therefore not the applicant's first choice. Fractional counts are not affected.

## 1.5 – 2026-12-08

- **Vinnova is always counted fractionally.** A check against the API on 8 December 2026 confirmed that Vinnova's subject order changes between days but not between calls on the same day, and that our code keeps the order it gets. Vinnova's "first subject" therefore means nothing. New column `amne.vikt_forsta`: 1 for the first subject at VR, Forte and Formas, and 1/n for every subject at Vinnova. All first-subject figures use it, so Vinnova's subjects are counted fractionally even when "first subject" is chosen, and the dashboard says so. Sorting by code was tried and rejected, because the lowest code always wins (about 2,700 Vinnova applications moved to Natural sciences).
- In the sex analysis per research area, a Vinnova application counts in an area only if all its subjects lie there.
- **Undecided applications:** the 7 December fetch holds 56 VR applications with a decision date of 1 December 2026 but status "Ej beslutad". The analyses already left them out, but the dashboard's total counted them. The correct number of decided applications is 142,767, not 142,823.
- `results/dashboard/meta.csv` is renamed `facts.csv` (dataset id `facts`): in the published dashboard a data set with the id `meta` took over the page's title.
- Tests updated for undecided applications and for Chalmers' new name in the API ("Chalmers tekniska högskola"). New test of the first-subject weights.

## Publication on GitHub – 2026-12-08

- The repository is on GitHub as a private repository, `coxsackie/grant-rates-sweden`. Before upload, the whole history was checked: it contains no API keys, reference numbers or row-level data. The author e-mail in all commits was replaced with GitHub's anonymous address. The project's local working notes were removed from the history and are kept out of Git.
- Licences: the code is under MIT, and the aggregated results in `results/` are under CC0 1.0 (public domain).
- The README has new sections on authorship and on licence and how to cite.

## Update routine – 2026-12-08

- The data and the dashboard are updated twice a year, in January and July. This is stated in the README and on the dashboard's "About the data" tab.
- New script `update.sh` runs the full update and the tests and saves a log with counts only, outside the repository. It never publishes anything. The steps are described in `docs/update_routine.md`.
- The README links to the dashboard.

## GitHub Pages – 2026-12-08

- The dashboard is also published on GitHub Pages: <https://coxsackie.github.io/grant-rates-sweden-site/>. The page lives in a separate public repository with only the built page and the aggregated data, so the main repository can stay private.
- `web/bygg_pages.py` builds the page and `web/publicera_pages.sh` publishes it. This version counts visits anonymously with GoatCounter, which uses no cookies and stores no IP addresses.

## Review fixes – 2026-12-08

- **Text on women and men:** the overview no longer says that women at VR apply where competition is harder. The data do not show why the figures differ. The text now describes the pattern: at VR women are granted slightly less often overall; within the same call the difference disappears on average but goes in different directions between research areas (less often in medical and health sciences and in social sciences, more often in natural sciences and engineering). It also says that the aim is to provide data, not to find the causes of the differences.
- **Fixed and current prices:** the buttons were placed above a chart that always compares current prices with the consumer price index, so it looked as if they did nothing. They now sit below that chart, with a note on which charts they change. The chart of the median grant per year of funding now also follows the buttons, so `funds_time.csv` has current prices for `median_grant_year`.
- The rule for Vinnova in the comparison of women and men per research area is now also explained on the dashboard's "About the data" tab.
- The sentence on funds in fixed prices under "The money" is removed, since the same figure is in the overview.
- The explanatory paragraph above the odds ratio chart for women and men is removed. The card is now titled "Women compared with men, per funder".
- The main repository is public from 2026-12-08, after the whole history was checked again.
- The "About the data" tab links to the public repository.

## Research institutes – 2026-12-08

- Twelve research institutes are now shown next to the universities, at the suggestion of a reader: RISE, Swerim, IVL Svenska Miljöinstitutet, Statens väg- och transportforskningsinstitut (VTI), Sveriges meteorologiska och hydrologiska institut (SMHI), Totalförsvarets forskningsinstitut (FOI), Statens veterinärmedicinska anstalt (SVA), Statens geotekniska institut (SGI), Institutet för rymdfysik (IRF), Institutet för arbetsmarknads- och utbildningspolitisk utvärdering (IFAU), Naturhistoriska riksmuseet and Nordiska Afrikainstitutet. They are listed under their own heading in the applicant filter and have the same profile as a university on the University tab. The ranking of all universities, the overview sentence on universities and the chart of the 20 universities that received most still cover universities only.
- Institutes are matched by organisation name against `config/institut.csv`, since companies have no organisation number in the database. RISE (Research Institutes of Sweden) includes its subsidiaries and the institutes that were merged into it (SP, Swerea, Swedish ICT with Acreo, SICS and Viktoria, Innventia, JTI and Glafo). Swerim includes its predecessor Swerea MEFOS. Swerea KIMAB is counted as RISE, since most of it became RISE KIMAB. Names are matched without regard to upper or lower case. Institutes that are foundations, such as Skogforsk, Stockholm Environment Institute and Institutet för framtidsstudier, cannot be shown, because names of foundations and associations are not stored (rule 3).
- RISE, Swerim and IVL are companies and are counted only at Vinnova. At Formas, Forte and VR the API leaves out the name of 13–30 % of rejected applicant companies but of no granted one, so their grant rates there would be too high (IVL would seem to have 36 of 36 Formas applications granted). Their applications to those funders stay under "Other organisations". Granted funds are complete and include all funders.

## Regions – 2026-12-08

- The 21 regions are now shown next to the universities and research institutes, under their own heading in the applicant filter, with the same profile as a university. Regions are applicants in 2,793 decided applications and received about 2.3 billion SEK. Their applications and money were already in all totals; before, they appeared only under "Other organisations".
- Regions are matched by organisation number against `config/regioner.csv`, so former county-council names (landsting) and units such as a region's centre for clinical research count as one region. Region Gotland is included; it has a municipal organisation number.
- The ranking of all universities, the overview sentence on universities and the chart of the 20 universities that received most still cover universities only.

## Co-applicants – 2026-12-09

- The method text on the dashboard and in `docs/method.md` now explains, after a reader's question, that the university is the main applicant's organisation and that co-applicant organisations are not counted. VR, Forte and Formas list co-applicant organisations only for granted applications in their open data, so counting them would inflate grant rates; Vinnova lists them for both. A university's role as co-applicant is therefore not visible.
- The text on granted funds now says that they are decided amounts, not disbursements, and that at VR, Forte and Formas about 99 % of funds go to the organisation leading the project, against 23 % to other organisations at Vinnova. No data or figures changed.

## Correction: who receives the funds – 2026-12-09

- **Corrected figure:** the method text said that at Vinnova 23 % of granted funds go to other organisations than the one leading the project. A recomputation after a reader's question gives 35 %; how 23 % was arrived at could not be traced. At Vinnova 41 % of grants have more than one receiving organisation. At VR, Forte and Formas 96–99 % of funds go to the leading organisation (the text said about 99 %), and 2–3 % of grants have more than one recipient. For 1–6 % of funds the leading organisation's name is not stored (rule 3), so the receiver cannot be compared.
- New script `src/04d_mottagare.py`, run by `run_all.sh`, computes these shares in `results/funds_recipients.csv`, so they can be checked at each update. No other data or figures changed.
