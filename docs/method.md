# Method

## Data

All decided applications (granted and rejected) from the shared open APIs of VR, Forte, Formas and Vinnova (GDP, *Gemensamma dataprojektet*). VR, Forte and Formas have data from 2016 (2016 is incomplete); Vinnova from 2010. Withdrawn applications, applications rejected on formal grounds and declined grants are not in the APIs, so counts are slightly lower than the funders' own statistics. Every fetched year matches the API's year total, and two calls are checked against the funders' own figures (`src/03_kontroller.py`).

## Grant rate

Granted divided by granted plus rejected. 95 % confidence intervals are Wilson intervals.

## Research subjects, subject groups and research areas

Applicants state one to three research subjects from Statistics Sweden's *Standard för svensk indelning av forskningsämnen* (SSIF 2025). Subject group and research area are not a separate classification but the start of the subject's code:

| Level | Digits | Example |
|---|---|---|
| Research subject | 5 | 30215 Psychiatry (*Psykiatri*) |
| Subject group | first 3 | 302 Clinical medicine (*Klinisk medicin*) |
| Research area | first 1 | 3 Medical and health sciences (*Medicin och hälsovetenskap*) |

There are 6 areas, 42 subject groups and just under 300 subjects. Swedish names come from Statistics Sweden (`config/ssif2025.csv`, built by `src/00_ssif.py`). English names (`config/ssif2025_en.csv`) are the project's own translations, based on the OECD fields of research that SSIF builds on.

### Older subject codes (SSIF 2011)

About 9 % of subjects were stated in the 2011 standard. They are translated with Statistics Sweden's translation key (`config/ssif2011_till_2025.csv`):

- An old subject that matches one new subject gets the new one.
- An old subject split into several new subjects keeps only its subject group and area. The group is set when all new subjects lie in one group, or when one of them stays in the original group. Example: 30302 *Public health, global health, social medicine and epidemiology* was split into 30116 Epidemiology (group 301) and 30311 Public health (group 303), and is counted in group 303.
- After translation, 0.1 % of subjects lack a subject group. The research area is always known.

The original code and name are kept in the database (`amne.ssif_kod_original`, `amne.ssif_namn_original`).

### Counting applications with several subjects

Example: an application lists 30215 Psychiatry first and 50101 Psychology second.

- **First subject**: the whole application counts in subject group 302 and area 3.
- **Fractional**: the application counts as one half in group 302 and area 3, and one half in group 501 and area 5. With three subjects each gets one third; two subjects in the same group give that group both shares.

The grant rate per group is the granted shares divided by all decided shares. Both methods add up to the same total number of applications. The fractional count gives more weight to subjects often listed second or third. Applications without a subject are reported as "No subject stated".

**Vinnova has no first subject.** Vinnova's API gives an application's subjects in an order that changes from day to day: between the fetches of 2 November and 7 December 2026, 13,005 of 18,402 Vinnova applications with several subjects changed order, against 31 applications at the other three funders together. Fetching the same month three times within minutes gave the same order each time, so the order probably changes when Vinnova rebuilds its open data. The GDP standard does not say that the order means anything. Vinnova's applications are therefore always counted fractionally, also when "first subject" is chosen; for VR, Forte and Formas the first subject is the one listed first. Sorting Vinnova's subjects by code was tried and rejected: the lowest code would always win and move about 2,700 applications to Natural sciences (area 1).

The sex analysis per research area needs one area per application. There, a Vinnova application counts in an area only if all its subjects lie in that area; the others are left out of the per-area results and form their own category, "Several areas", in the adjusted model.

### Breadth of subjects (interdisciplinarity)

Every application with at least one subject is placed in one class, by how many different subject groups and research areas its subjects cover:

| Class | Rule | Example |
|---|---|---|
| One subject | only one subject stated | 30215 |
| Several subjects, same group | all subjects share the first three digits | 30215 Psychiatry + 30212 Surgery |
| Several groups, same area | different groups, same first digit | 30215 Psychiatry + 30305 Nursing |
| Several research areas | subjects with different first digits | 30215 Psychiatry + 50101 Psychology |

Subjects are the applicant's own classification, and how many are stated also depends on the funder's application form. At Forte nearly everyone states a single subject, so low breadth there says little about how interdisciplinary the research is.

## Grant types and career stages

Grant forms are grouped by name (`config/bidragsform_kategori.csv`). Project grants in the funder's annual open call (VR's large call, Forte's and Formas' annual open calls; `config/oppna_utlysningar.csv`) are kept apart from project grants in targeted calls. Career grants are split into postdoc, early (e.g. establishment grants), mid (e.g. consolidation grants) and senior (e.g. council professorships). Vinnova has no grant forms in the data.

## Universities and co-applicants

The university is the main applicant's organisation (the coordinating applicant organisation). Co-applicant organisations are not counted. VR, Forte and Formas list them only for granted applications in their open data, not for rejected ones, so counting them would inflate grant rates. Vinnova lists co-applicants for both granted and rejected applications. A university's participation as co-applicant is therefore not visible, which may underestimate universities that are more often co-applicants than main applicants.

## Sex differences

Sex refers to the main applicant. Odds ratios (women vs men) are given crude, within call (Mantel–Haenszel, stratified by call × decision year × grant form) and adjusted (logistic regression on decision year, research area and grant type). Per research area: within call, and adjusted for decision year and grant type.

## Granted funds and fixed prices

Granted funds are amounts decided for the whole grant period, per year and receiving organisation, in current prices. They are not disbursements. At VR, Forte and Formas 96–99 % of funds go to the organisation leading the project, and nearly all grants have a single recipient; funds passed on to co-applicants at other universities are not visible. At Vinnova 41 % of grants have several recipients, and 35 % of funds go to other organisations than the one leading the project. The shares are computed by `src/04d_mottagare.py` (`results/funds_recipients.csv`). Fixed 2025 prices use Statistics Sweden's consumer price index as annual averages (`config/kpi.csv`, built by `src/00_kpi.py`); 2026 uses the 2025 index. For 22 % of Formas grants (from 2019) the API gives no amount, so Formas funds are underestimated.

## Expected grant rate per university

Universities apply to different calls, and competition differs a lot between calls, so a raw grant rate says little about how well a university does. The expected grant rate gives each application the grant rate of everyone who applied in the same call, decision year and grant form. Summed over a university's applications this gives the number of grants it would get if it did as well as everyone else in the same calls. The ratio of actual to expected grants is above 1 when the university is granted more often than others in the same calls, and below 1 when less often. It is shown with a 95 % interval (Byar's approximation to the Poisson distribution) for universities and years with at least 20 applications. The university is the coordinating applicant organisation.

## Funds against inflation

The dashboard compares funds granted per year in current prices with the consumer price index. Both are shown as three-year moving averages, indexed to 2017–2019 = 100, because large calls that only run some years make single years jump. When the funds line is below the price line, the money buys less than in 2017–2019. Research costs are mostly salaries, so a labour cost index might show a somewhat different picture.

## Privacy and publication

Published tables and the dashboard use aggregated files only. Cells with fewer than 5 applications are removed, and amounts resting on fewer than 5 grants are blanked. Removed cells can in some cases be worked out by subtracting published cells from a total; there is no secondary suppression yet.
