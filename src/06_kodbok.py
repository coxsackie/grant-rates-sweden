"""Step 6: codebook (metadata for every variable).

Reads the database schema and the header of every published CSV file, and writes:
  docs/codebook.md                 all tables and files, with type, fill rate and description
  results/dashboard/codebook.csv   the dashboard's files, in Swedish and English
Stops with an error if a column has no description, or a description names a column that
does not exist, so the codebook cannot drift from the data.
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

PROJEKT = Path(__file__).resolve().parents[1]
DB = PROJEKT.parent / "anslag-privat" / "db" / "anslag.duckdb"
RES = PROJEKT / "results"

# ---------------------------------------------------------------------------------------------
# Column descriptions shared by several files: (English, Swedish)
GEMENSAM = {
    "finansiar": ("Funder: VR, FORTE, FORMAS or VINNOVA ('*' = all)", "Finansiär: VR, FORTE, FORMAS eller VINNOVA ('*' = alla)"),
    "ar": ("Decision year of the application (latest date in beslut[]); '*' = all years", "Ansökans beslutsår (senaste datum i beslut[]); '*' = alla år"),
    "beslutsar": ("Decision year of the application", "Ansökans beslutsår"),
    "beslutade": ("Decided applications (granted + rejected)", "Beslutade ansökningar (beviljade + avslagna)"),
    "beviljade": ("Granted applications", "Beviljade ansökningar"),
    "ansokningar": ("Number of applications", "Antal ansökningar"),
    "beviljandegrad": ("Grant rate = granted / decided (0–1)", "Beviljandegrad = beviljade / beslutade (0–1)"),
    "ci_lag": ("Lower bound of 95 % Wilson confidence interval", "Nedre gräns, 95 % Wilson-konfidensintervall"),
    "ci_hog": ("Upper bound of 95 % Wilson confidence interval", "Övre gräns, 95 % Wilson-konfidensintervall"),
    "dold": ("True if the cell had fewer than 5 decided applications and its values are blanked", "Sant om cellen hade färre än 5 beslutade ansökningar och värdena är dolda"),
    "msek": ("Granted amount, SEK millions, current prices, whole grant period", "Beviljat belopp, miljoner kronor, löpande priser, hela bidragsperioden"),
    "bidragstyp": ("Grant type: projekt_oppen, projekt_riktad, karriar_postdok, karriar_tidig, karriar_mellan, karriar_senior, miljo, samverkan, innovation, infrastruktur, kommunikation, vinnova (see config/bidragsform_kategori.csv)",
                   "Bidragstyp: projekt_oppen, projekt_riktad, karriar_postdok, karriar_tidig, karriar_mellan, karriar_senior, miljo, samverkan, innovation, infrastruktur, kommunikation, vinnova (se config/bidragsform_kategori.csv)"),
    "kon": ("Main applicant's sex: K = woman, M = man, _unknown, '*' = all", "Huvudsökandes kön: K = kvinna, M = man, _unknown = okänt, '*' = alla"),
    "omrade": ("SSIF 2025 research area (first digit of the subject code); '_none' = no subject; '*' = all", "SSIF 2025-forskningsområde (första siffran i ämneskoden); '_none' = inget ämne; '*' = alla"),
    "grupp": ("SSIF 2025 subject group (first three digits); '_none' = no subject; '*' = all", "SSIF 2025-ämnesgrupp (tre första siffrorna); '_none' = inget ämne; '*' = alla"),
    "utlysning": ("Call title as given by the funder (whitespace normalised)", "Utlysningens titel enligt finansiären (blanksteg normaliserade)"),
    "p": ("Two-sided p-value", "Tvåsidigt p-värde"),
}

# ---------------------------------------------------------------------------------------------
# Database tables (local only, never published). English.
DB_TABELLER = {
    "ansokan": ("One row per decided application.", {
        "ansokan_id": "Random UUID, the key for joins. Not derived from any official identifier.",
        "diarienummer": "The funder's reference number (API: diarienummer). Stored locally only; never published.",
        "finansiar": "Funder (VR, FORTE, FORMAS, VINNOVA).",
        "beslutsdatum": "Latest date in the API's beslut[] list (date part).",
        "beslutsar": "Year of beslutsdatum.",
        "status": "API status: Beviljad (granted) or Avslagen (rejected). 'Ej beslutad' did not occur.",
        "sokande_kon": "Sex of the person with role SökandeAnsvarigPerson (rejected) or AnsvarigPerson (granted): Kvinna, Man or NULL ('Ej angivet' and missing become NULL).",
        "sokt_belopp": "Requested amount (API: soktBelopp).",
        "sokt_belopp_valuta": "Currency of the requested amount (API: soktBeloppValuta), almost always SEK.",
        "beviljat_belopp_totalt": "Sum of beviljat_belopp.belopp for the application (SEK, current prices). NULL for rejected applications and for granted ones without amounts in the API.",
        "bidragsform": "Grant form (API: bidragsform.namn). Missing for Vinnova.",
        "stodform": "Support form (API: bidragsform.stodform.namn). Missing for Vinnova.",
        "utlysning_titel": "Call title (API: utlysning.titel).",
        "bidragstyp": "Derived grant type, from bidragsform and the call title with the rules in config/bidragsform_kategori.csv and config/oppna_utlysningar.csv (see docs/technical.md).",
        "karriarfas": "Career stage for career grants: postdok, tidig, mellan, senior; otherwise NULL.",
        "titel": "Project title in Swedish (API: titel). Never published.",
        "titel_eng": "Project title in English (API: titelEng). Never published.",
        "kallfil": "Name of the raw JSON-lines file the row came from (provenance).",
    }),
    "amne": ("One row per stated research subject.", {
        "ansokan_id": "Key to ansokan.",
        "ordning": "Order in which the applicant stated the subject (1 = first).",
        "antal_amnen": "Number of subjects stated on the application (for fractional counting, weight 1/antal_amnen).",
        "ssif_kod_original": "Subject code as given by the API (SSIF 2025 or SSIF 2011).",
        "ssif_namn_original": "Subject name as given by the API.",
        "omkodad_fran_2011": "True if the code was not an SSIF 2025 code and was translated with SCB's key.",
        "ssif_kod": "SSIF 2025 subject code (5 digits); NULL when an SSIF 2011 subject was split across several SSIF 2025 subjects.",
        "ssif_namn": "SSIF 2025 name of ssif_kod (from config/ssif2025.csv).",
        "ssif_niva3": "SSIF 2025 subject group (3 digits), see docs/technical.md for split SSIF 2011 subjects.",
        "ssif_niva3_namn": "Name of the subject group.",
        "ssif_niva1": "SSIF 2025 research area (1 digit).",
        "ssif_niva1_namn": "Name of the research area.",
    }),
    "organisation": ("One row per organisation and role on an application.", {
        "ansokan_id": "Key to ansokan.",
        "roll": "Role: SökandeKoordinator (rejected), Koordinator or FinansieradOrganisation (granted), MedsökandeOrganisation (Vinnova).",
        "typ": "Organisation type from the API, e.g. 'Universitet och högskolor', 'Företag', 'Offentlig förvaltning'.",
        "lan": "County.",
        "landskod": "Country code.",
        "namn": "Organisation name. NULL for types that may be private persons ('Ideella föreningar, stiftelser, fysiska personer mm', 'Ospecificerad') and for companies whose number looks like a personal identity number.",
        "organisationsnummer": "Organisation number, only for 'Universitet och högskolor', 'Offentlig förvaltning' and 'Övriga offentliga organisationer'.",
        "sokande_org": "True for the coordinating applicant organisation (roll SökandeKoordinator or Koordinator).",
    }),
    "beviljat_belopp": ("Granted amount per application, year and receiving organisation, from /finansieradeaktiviteter.", {
        "ansokan_id": "Key to ansokan.",
        "ar": "Calendar year of the payment (API: beslutadFinansiering[].ar).",
        "belopp": "Amount in SEK, current prices.",
        "organisation": "Receiving organisation's name (same privacy rule as organisation.namn).",
        "organisationsnummer": "Receiving organisation's number (same rule as organisation.organisationsnummer).",
        "organisation_typ": "Receiving organisation's type.",
    }),
    "larosate": ("One name per university organisation number: the name used in the most recent decision.", {
        "organisationsnummer": "University organisation number.",
        "namn": "Canonical name.",
    }),
    "nyckelord": ("Keywords (API: nyckelord[].namn). Not used in v1 analyses.", {
        "ansokan_id": "Key to ansokan.", "nyckelord": "Keyword."}),
    "program": ("Vinnova programmes (API: program[].titel).", {
        "ansokan_id": "Key to ansokan.", "program": "Programme title."}),
    "kategori_finansiar": ("The funder's own categorisation (API: kategoriseringFinansiar[].namn).", {
        "ansokan_id": "Key to ansokan.", "kategori": "Category."}),
    "korning": ("Fetch log, one row per fetched period (copy of checks/korning_log.csv).", {
        "lopnr": "Row number in the log (later rows win).",
        "datum": "Date of the fetch.",
        "finansiar": "Funder.",
        "period": "Year (sample) or year-month (full fetch).",
        "typ": "full or sampleN.",
        "antal_hamtade": "Applications written for the period.",
        "x_totalrecords": "The API's total count for the period (response header x-totalrecords).",
        "beviljade": "Granted applications among them.",
        "fa_traff": "Granted applications matched in /finansieradeaktiviteter.",
        "fa_saknas": "Granted applications not found there.",
        "dubbletter": "Duplicates skipped within the period.",
        "kodversion": "Git commit of the code ('+local' = uncommitted changes in src).",
        "fa_utan_belopp": "Matched funded activities without any amount.",
    }),
}

# ---------------------------------------------------------------------------------------------
# Published files. Per-file descriptions override GEMENSAM. English, plus Swedish for dashboard files.
FILER = {
    "results/population_per_finansiar_ar.csv": ("Exact counts per funder, decision year and status from the API's x-totalrecords (src/01b_rakna_status.py, 04_analys.py).", {
        "Beviljad": "Granted applications.", "Avslagen": "Rejected applications.", "Ej beslutad": "Undecided applications.",
        "totalt": "All applications in the period.", "hamtad": "Date counted."}),
    "results/applicant_universities.csv": ("Applications per coordinating university and funder (cells < 5 removed).", {
        "namn": "University (canonical name).", "andel": "Share of the funder's applications, %."}),
    "results/grant_rate_gender.csv": ("Grant rate by main applicant's sex and funder.", {"kon": "Kvinna or Man."}),
    "results/grant_rate_ssif1_first_subject.csv": ("Grant rate by research area (first stated subject) and funder.", {
        "omrade": "Research area name (Swedish); 'Missing' = no subject."}),
    "results/grant_rate_ssif3.csv": ("Grant rate per SSIF subject group and funder, by first subject and fractionally.", {
        "grupp": "Subject group code.", "namn": "Subject group name.",
        "beslutade_forsta": "Decided, first subject.", "beviljade_forsta": "Granted, first subject.",
        "beslutade_frak": "Decided, fractional (sum of 1/n).", "beviljade_frak": "Granted, fractional.",
        "grad_forsta": "Grant rate, first subject.", "lag_forsta": "Lower 95 % CI.", "hog_forsta": "Upper 95 % CI.",
        "grad_frak": "Grant rate, fractional.", "lag_frak": "Lower 95 % CI.", "hog_frak": "Upper 95 % CI."}),
    "results/university_funds_by_funder_msek.csv": ("Granted SEK millions per receiving university and funder, all decision years.", {
        "namn": "University.", "VR": "From VR.", "FORTE": "From Forte.", "FORMAS": "From Formas.", "VINNOVA": "From Vinnova.", "totalt": "Total."}),
    "results/sex_differences.csv": ("Women vs men per funder (src/04b_konsskillnader.py).", {
        "n_kvinnor": "Decided applications, women.", "n_man": "Decided applications, men.",
        "grad_kvinnor": "Grant rate, women.", "grad_man": "Grant rate, men.",
        "diff_procentenheter": "Difference women − men, percentage points.", "diff_lag": "Lower 95 % Newcombe CI.", "diff_hog": "Upper 95 % Newcombe CI.",
        "p_chi2": "Chi-square test p-value.",
        "or_okorr": "Crude odds ratio women vs men.", "or_okorr_lag": "Lower 95 % CI (Woolf).", "or_okorr_hog": "Upper 95 % CI (Woolf).",
        "or_inom_utlysning": "Mantel–Haenszel OR, strata call × decision year × grant form.", "or_inom_lag": "Lower 95 % CI.", "or_inom_hog": "Upper 95 % CI.",
        "p_inom": "Mantel–Haenszel test p-value.", "antal_strata": "Number of strata with both sexes.",
        "or_justerad": "OR from binomial GLM: granted ~ woman + year + area + grant type (programme for Vinnova).", "or_just_lag": "Lower 95 % CI.", "or_just_hog": "Upper 95 % CI.", "p_justerad": "Wald p-value."}),
    "results/sex_differences_by_area.csv": ("Women vs men per funder and research area (first subject).", {
        "omrade": "Research area name (Swedish).", "n": "Decided applications.",
        "or_inom_utlysning": "Mantel–Haenszel OR, strata call × year × grant form.", "lag": "Lower 95 % CI.", "hog": "Upper 95 % CI.",
        "or_justerad": "OR from binomial GLM: granted ~ woman + year + grant type.", "just_lag": "Lower 95 % CI.", "just_hog": "Upper 95 % CI.", "p_justerad": "Wald p-value."}),
    "results/sex_differences_by_year.csv": ("Crude difference women − men per funder and year (years with ≥ 20 of each sex).", {
        "n_kvinnor": "Decided, women.", "n_man": "Decided, men.", "diff_procentenheter": "Difference, percentage points.",
        "lag": "Lower 95 % Newcombe CI.", "hog": "Upper 95 % Newcombe CI."}),
    "results/funds_per_decision_year.csv": ("Granted amounts per funder and decision year (src/04c_belopp_och_typer.py).", {
        "med_belopp": "Granted applications with an amount.", "median_msek": "Median grant, SEK m.", "medel_msek": "Mean grant, SEK m.",
        "msek_2025": "msek in fixed 2025 prices (CPI).", "median_msek_2025": "Median, 2025 prices.", "medel_msek_2025": "Mean, 2025 prices."}),
    "results/funds_per_payment_year.csv": ("Amounts per funder and calendar year of payment, for grants decided from 2016.", {
        "ar": "Calendar year of payment.", "msek_2025": "msek in 2025 prices."}),
    "results/grant_size_open_project_grants.csv": ("Typical open-call project grant per funder and decision year (Vinnova: all grants).", {
        "n": "Grants with an amount.", "median_msek": "Median grant, SEK m, current prices.", "median_msek_real": "Median, 2025 prices.",
        "median_per_ar_real": "Median of amount / number of payment years, 2025 prices.", "median_ar": "Median number of payment years."}),
    "results/grant_types.csv": ("Grant rate, size and sex differences per grant type and funder.", {
        "median_msek": "Median granted amount, SEK m.", "andel_kvinnor": "Share of women among main applicants.",
        "grad_kvinnor": "Grant rate, women.", "grad_man": "Grant rate, men.",
        "or_kvinnor_inom_utlysning": "Mantel–Haenszel OR women vs men, strata call × year.", "or_lag": "Lower 95 % CI.", "or_hog": "Upper 95 % CI.", "or_p": "p-value.",
        "andel_medel": "Share of the funder's granted SEK."}),
    "results/grant_types_per_year.csv": ("Granted and decided per funder, grant type and year.", {"sum": "Granted.", "size": "Decided."}),
    "results/interdisciplinarity.csv": ("Grant rate by breadth of stated subjects; last row per funder is a Mantel–Haenszel OR (across areas vs rest, strata call × year).", {
        "typ": "Breadth class, or the OR row.", "andel": "Share of the funder's applications.",
        "beviljandegrad": "Grant rate (or the OR on the OR row).", "ci_lag": "Lower 95 % CI.", "ci_hog": "Upper 95 % CI."}),
    "results/interdisciplinarity_share_per_year.csv": ("Share of applications spanning several research areas.", {"andel": "Share (0–1)."}),
    "results/calls.csv": ("Every call title and decision year with ≥ 5 decided applications.", {
        "sokande_per_bidrag": "Decided applications per granted application."}),
    "results/ai_validation.csv": ("Granted applications: AI signals in title, keywords, SSIF subject and call compared with strong AI terms in the abstract (src/08_ai_identifiering.py). ALL = all funders.", {
        "abstract_min_mentions": "Mentions of strong AI terms needed in the abstract to count it as AI (1 or 2).",
        "granted_with_abstract": "Granted applications with an abstract.",
        "ai_by_abstract": "Of these, applications whose abstract has at least that many strong AI terms.",
        "found_T": "AI by abstract and found by the title.", "recall_T": "found_T / ai_by_abstract.",
        "signal_T": "Applications with an AI title.", "signal_T_abstract_silent": "AI title but no AI term in the abstract.",
        "found_TK": "Found by title or keywords.", "recall_TK": "found_TK / ai_by_abstract.",
        "signal_TK": "Applications with an AI title or keyword.", "signal_TK_abstract_silent": "Of these, no AI term in the abstract.",
        "found_TKS": "Found by title, keywords or SSIF subject (no call title).", "recall_TKS": "found_TKS / ai_by_abstract.",
        "signal_TKS": "Applications with a title, keyword or SSIF signal.", "signal_TKS_abstract_silent": "Of these, no AI term in the abstract.",
        "found_TKSM": "Found by title, keywords, SSIF subject or a medium-tier term (AI inside a word).", "recall_TKSM": "found_TKSM / ai_by_abstract.",
        "signal_TKSM": "Applications with a T, K, S or M signal.", "signal_TKSM_abstract_silent": "Of these, no AI term in the abstract.",
        "found_TKSUM": "Found by any signal including the medium tier.", "recall_TKSUM": "found_TKSUM / ai_by_abstract.",
        "signal_TKSUM": "Applications with any signal including the medium tier.", "signal_TKSUM_abstract_silent": "Of these, no AI term in the abstract.",
        "found_TKSU": "Found by title, keywords, SSIF 2011 subject 10207/10208 or an AI call.", "recall_TKSU": "found_TKSU / ai_by_abstract.",
        "signal_TKSU": "Applications with any of the four signals.", "signal_TKSU_abstract_silent": "Of these, no AI term in the abstract.",
        "missed_TKSU": "AI by abstract but no signal.", "missed_TKSU_caught_by_weak_title_term": "Of the missed, those with a weak AI term (algorithm, data-driven, predictive model, robot/autonomous) in the title."}),
    "results/ai_validation_per_year.csv": ("As ai_validation.csv per funder and decision year, abstract with at least 1 mention.", {
        "granted_with_abstract": "Granted applications with an abstract.", "ai_by_abstract": "With a strong AI term in the abstract.",
        "recall_T": "Share of them found by the title.", "recall_TKSU": "Share found by any signal."}),
    "results/ai_missed_terms.csv": ("Strong AI terms in the abstracts of granted applications that no signal found.", {
        "term": "Term group from config/ai_termer.csv.", "missed_applications": "Missed applications whose abstract uses the term.",
        "median_mentions": "Median number of strong AI mentions in those abstracts."}),
    "results/calls_competition_per_year.csv": ("Applications by the grant rate of their call.", {
        "klass": "Grant-rate class of the call.", "andel": "Share of the funder's applications that year."}),
}

DASH = {
    "results/dashboard/cube.csv": (("Aggregate cube: every combination of funder × year × university × sex × area × group ('*' = all). Cells with < 5 applications removed.",
                                    "Aggregerad kub: varje kombination av finansiär × år × lärosäte × kön × område × grupp ('*' = alla). Celler med < 5 ansökningar borttagna."), {
        "larosate": ("Coordinating applicant university (canonical name); '_other' = other organisations; '*' = all", "Koordinerande sökande lärosäte; '_other' = övriga organisationer; '*' = alla"),
        "n": ("Decided applications, first-subject count (blank if < 5)", "Beslutade ansökningar, räknat efter första ämne (tom om < 5)"),
        "bev": ("Granted applications, first-subject count", "Beviljade ansökningar, första ämne"),
        "nf": ("Decided applications, fractional count (sum of 1/n)", "Beslutade ansökningar, fraktionerad räkning (summa av 1/n)"),
        "bevf": ("Granted applications, fractional count", "Beviljade ansökningar, fraktionerad räkning"),
        "msek": ("Granted SEK millions (whole grant period), first-subject weights", "Beviljade miljoner kronor (hela perioden), vikter efter första ämne"),
        "msekf": ("Granted SEK millions, fractional weights", "Beviljade miljoner kronor, fraktionerade vikter")}),
    "results/dashboard/funds.csv": (("Granted SEK millions per receiving university, funder and decision year (cells with < 5 grants blank).",
                                     "Beviljade miljoner kronor per mottagande lärosäte, finansiär och beslutsår (celler med < 5 bidrag tomma)."), {
        "larosate": ("Receiving university", "Mottagande lärosäte"),
        "bidrag": ("Number of grants", "Antal bidrag")}),
    "results/dashboard/funds_time.csv": (("Funds over time per funder and year, by measure.", "Medel över tid per finansiär och år, per mått."), {
        "matt": ("Measure: committed (per decision year), paid (per payment year), median_grant, median_grant_year (per year of funding)",
                 "Mått: committed (per beslutsår), paid (per utbetalningsår), median_grant (typiskt bidrag), median_grant_year (per bidragsår)"),
        "n": ("Number of grants behind the value", "Antal bidrag bakom värdet"),
        "lopande": ("SEK millions, current prices", "Miljoner kronor, löpande priser"),
        "fast": ("SEK millions, fixed 2025 prices (CPI)", "Miljoner kronor, fast pris 2025 (KPI)")}),
    "results/dashboard/grant_types.csv": (("Applications per funder × year × sex × grant type ('*' = all); cells < 5 removed.",
                                           "Ansökningar per finansiär × år × kön × bidragstyp ('*' = alla); celler < 5 borttagna."), {
        "n": ("Decided applications", "Beslutade ansökningar"), "bev": ("Granted applications", "Beviljade ansökningar"),
        "median_msek": ("Median granted amount, SEK millions (blank if < 5 grants)", "Median beviljat belopp, miljoner kronor (tom om < 5 bidrag)")}),
    "results/dashboard/interdisciplinarity.csv": (("Applications per funder × year × breadth of subjects ('*' = all).", "Ansökningar per finansiär × år × ämnesbredd ('*' = alla)."), {
        "typ": ("Breadth: one, subjects (same group), groups (same area), areas (several areas)", "Bredd: one (ett ämne), subjects (samma grupp), groups (samma område), areas (flera områden)"),
        "n": ("Decided applications", "Beslutade ansökningar"), "bev": ("Granted applications", "Beviljade ansökningar")}),
    "results/dashboard/calls.csv": (("Every call title and decision year with ≥ 5 decided applications.", "Varje utlysning och beslutsår med minst 5 beslutade ansökningar."), {}),
    "results/dashboard/sex_or.csv": (("Odds ratios women vs men per funder ('*' area = overall) and research area.", "Oddskvoter kvinnor mot män per finansiär (område '*' = totalt) och forskningsområde."), {
        "omrade": ("Research area code; '*' = all areas", "Forskningsområdets kod; '*' = alla"),
        "metod": ("crude, within_call (Mantel–Haenszel: call × year × grant form) or adjusted (logistic regression)",
                  "crude (okorrigerad), within_call (Mantel–Haenszel: utlysning × år × bidragsform) eller adjusted (logistisk regression)"),
        "or": ("Odds ratio; > 1 favours women", "Oddskvot; > 1 gynnar kvinnor"),
        "lag": ("Lower 95 % CI", "Nedre 95 % KI"), "hog": ("Upper 95 % CI", "Övre 95 % KI"),
        "n": ("Decided applications", "Beslutade ansökningar")}),
    "results/dashboard/labels.csv": (("Names of SSIF 2025 research areas and subject groups.", "Namn på SSIF 2025-områden och ämnesgrupper."), {
        "kod": ("SSIF code (1 or 3 digits)", "SSIF-kod (1 eller 3 siffror)"), "niva": ("1 = area, 3 = group", "1 = område, 3 = grupp"),
        "sv": ("Swedish name (Statistics Sweden)", "Svenskt namn (SCB)"), "en": ("English name (project translation)", "Engelskt namn (projektets översättning)")}),
}


def beskriv(kol, egna, sprak=0):
    if kol in egna:
        v = egna[kol]
        return v[sprak] if isinstance(v, tuple) else v
    if kol in GEMENSAM:
        return GEMENSAM[kol][sprak]
    return None


def main():
    fel = []
    md = ["# Codebook", "",
          "Generated by `src/06_kodbok.py` from the database schema and the published files. "
          "Fill rates are computed on the current database. Do not edit by hand.", ""]

    con = duckdb.connect(str(DB), read_only=True)
    md += ["## Database (local only, `../anslag-privat/db/anslag.duckdb`)", ""]
    tabeller = [t for (t,) in con.execute("SELECT table_name FROM information_schema.tables ORDER BY 1").fetchall()]
    for t in tabeller:
        if t not in DB_TABELLER:
            fel.append(f"table {t} has no description")
            continue
        text, kol = DB_TABELLER[t]
        n = con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        md += [f"### `{t}` ({n:,} rows)", "", text, "", "| Column | Type | Filled | Description |", "|---|---|---|---|"]
        schema = con.execute(f"SELECT column_name, data_type FROM information_schema.columns WHERE table_name = '{t}' "
                             "ORDER BY ordinal_position").fetchall()
        for c, typ in schema:
            fylld = con.execute(f'SELECT avg(("{c}" IS NOT NULL)::INT) FROM {t}').fetchone()[0] or 0
            if c not in kol:
                fel.append(f"{t}.{c} has no description")
            md.append(f"| `{c}` | {typ} | {fylld:.0%} | {kol.get(c, '**MISSING**')} |")
        for c in set(kol) - {c for c, _ in schema}:
            fel.append(f"{t}.{c} is described but does not exist")
        md.append("")
    for t in set(DB_TABELLER) - set(tabeller):
        fel.append(f"table {t} is described but does not exist")
    con.close()

    md += ["## Raw files (local only, `../anslag-privat/raw/*.jsonl`)", "",
           "One JSON object per application, written by `src/01_hamta.py` after cleaning: `ansokan_id`, `diarienummer`, "
           "`finansiar`, `status`, `beslut[]` (`datum`, `typ`, `utfall`), `titel`, `titel_eng`, `sokt_belopp`, `sokt_belopp_valuta`, "
           "`sokande_kon`, `forskningsamnen[]` (`kod`, `namn`), `nyckelord[]`, `bidragsform`, `stodform`, `utlysning_titel`, "
           "`program[]`, `kategori_finansiar[]`, `organisationer[]` (`roll`, `typ`, `lan`, `landskod`, `namn`, `organisationsnummer`), "
           "`beviljat_belopp[]` (`ar`, `belopp`, `organisation`, `organisationsnummer`, `organisation_typ`). "
           "File names: `<fetch date>_<FUNDER>_<full|sampleN>_<period>.jsonl`.", ""]

    md += ["## Published result tables (`results/`)", ""]
    alla = {**FILER, **{k: (v[0][0], {c: d for c, d in v[1].items()}) for k, v in DASH.items()}}
    for fil in sorted(set(alla) | {str(p.relative_to(PROJEKT)) for p in RES.rglob("*.csv") if p.name != "codebook.csv"}):
        sokvag = PROJEKT / fil
        if not sokvag.exists():
            fel.append(f"{fil} is described but does not exist")
            continue
        if fil not in alla:
            fel.append(f"{fil} has no description")
            continue
        text, egna = alla[fil]
        kolumner = list(pd.read_csv(sokvag, nrows=0).columns)
        md += [f"### `{fil}`", "", text, "", "| Column | Description |", "|---|---|"]
        for c in kolumner:
            d = beskriv(c, egna)
            if d is None:
                fel.append(f"{fil}: column {c} has no description")
            md.append(f"| `{c}` | {d or '**MISSING**'} |")
        md.append("")

    rader = []
    for fil, ((en_fil, sv_fil), egna) in DASH.items():
        for c in pd.read_csv(PROJEKT / fil, nrows=0).columns:
            rader.append({"fil": Path(fil).name, "kolumn": c, "beskrivning": beskriv(c, egna, 1), "description": beskriv(c, egna, 0)})
        rader.append({"fil": Path(fil).name, "kolumn": "(file)", "beskrivning": sv_fil, "description": en_fil})
    pd.DataFrame(rader).to_csv(RES / "dashboard" / "codebook.csv", index=False)

    if fel:
        print("Codebook incomplete:\n  " + "\n  ".join(fel))
        sys.exit(1)
    (PROJEKT / "docs" / "codebook.md").write_text("\n".join(md), encoding="utf-8")
    print(f"docs/codebook.md and results/dashboard/codebook.csv written ({len(rader)} dashboard rows)")


if __name__ == "__main__":
    main()
