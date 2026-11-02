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

## Sex differences

Sex refers to the main applicant. Odds ratios (women vs men) are given crude, within call (Mantel–Haenszel, stratified by call × decision year × grant form) and adjusted (logistic regression on decision year, research area and grant type). Per research area: within call, and adjusted for decision year and grant type.

## Granted funds and fixed prices

Amounts are decided for the whole grant period, in current prices. Fixed 2025 prices use Statistics Sweden's consumer price index as annual averages (`config/kpi.csv`, built by `src/00_kpi.py`); 2026 uses the 2025 index. For 22 % of Formas grants (from 2019) the API gives no amount, so Formas funds are underestimated.

## Identifying AI-related applications

Applications are flagged as AI-related from their title, keywords, research subject (the SSIF 2011 subjects computer vision and robotics, and language technology; the SSIF 2025 subject Artificial intelligence is left out because it exists only from 2025) and call title, using a term list in Swedish and English (`config/ai_termer.csv`). For granted applications, the same terms in the abstract are used to check how many AI-related projects these signals miss. Rejected applications have no abstract in the APIs, so for them only titles, keywords, subjects and calls can be used.

## Privacy and publication

Published tables and the dashboard use aggregated files only. Cells with fewer than 5 applications are removed. Removed cells can in some cases be worked out by subtracting published cells from a total; there is no secondary suppression yet.
