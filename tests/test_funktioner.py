"""Unit tests of the cleaning, recoding, classification and statistics functions."""
import math

import pytest
from statsmodels.stats.proportion import proportion_confint


@pytest.mark.parametrize("k,n", [(0, 10), (1, 10), (5, 10), (10, 10), (232, 1607), (73, 1019), (3, 7)])
def test_wilson_matches_statsmodels(analys, k, n):
    p, lo, hi = analys.wilson(k, n)
    ref_lo, ref_hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    assert p == pytest.approx(k / n)
    assert lo == pytest.approx(ref_lo, abs=1e-4)
    assert hi == pytest.approx(ref_hi, abs=1e-4)


def test_wilson_empty(analys):
    assert all(math.isnan(x) for x in analys.wilson(0, 0))


def test_withheld_values_become_missing(hamta):
    assert hamta.tom("Ej öppna data") is None
    assert hamta.tom("  ej öppna data ") is None
    assert hamta.tom("") is None
    assert hamta.tom("Kvinna") == "Kvinna"
    assert hamta.tom(0) == 0


@pytest.mark.parametrize("nr,vantat", [
    ("197001011234", True),      # personal identity number with century
    ("700101-1234", True),       # personal identity number
    ("5560123456", False),       # limited company: digits 3-4 = 60
    ("202100-2932", False),      # university
    ("232100-0016", False),      # region
    ("", False), (None, False),
])
def test_personal_number_heuristic(hamta, nr, vantat):
    assert hamta.ser_ut_som_personnummer(nr) is vantat


def test_organisation_rules(hamta):
    uni = hamta.rensa_organisation({"typ": "Universitet och högskolor", "namn": "Uppsala universitet",
                                    "organisationsnummer": "202100-2932", "roll": "Koordinator"})
    assert uni["namn"] == "Uppsala universitet" and uni["organisationsnummer"] == "202100-2932"
    ideell = hamta.rensa_organisation({"typ": "Ideella föreningar, stiftelser, fysiska personer mm",
                                       "namn": "Anna Andersson", "organisationsnummer": "800101-1234"})
    assert ideell["namn"] is None and ideell["organisationsnummer"] is None
    firma = hamta.rensa_organisation({"typ": "Företag", "namn": "Anna Andersson Konsult",
                                      "organisationsnummer": "800101-1234"})
    assert firma["namn"] is None and firma["organisationsnummer"] is None
    ab = hamta.rensa_organisation({"typ": "Företag", "namn": "Exempel AB", "organisationsnummer": "556012-3456"})
    assert ab["namn"] == "Exempel AB" and ab["organisationsnummer"] is None


def test_clean_keeps_only_main_applicant_sex(hamta):
    a = {"diarienummer": "2020-01234", "status": "Avslagen", "titel": "T", "beslut": [],
         "personer": [{"namn": "X", "ORCID": "0000", "kon": "Man", "roll": "SökandeMedverkandePerson"},
                      {"namn": "Y", "ORCID": "1111", "kon": "Kvinna", "roll": "SökandeAnsvarigPerson"}],
         "beskrivning": "abstract", "organisationer": []}
    ut = hamta.rensa(a, "VR", [])
    assert ut["sokande_kon"] == "Kvinna"
    assert "personer" not in ut and "beskrivning" not in ut
    assert "X" not in str(ut) and "0000" not in str(ut) and "abstract" not in str(ut)


def test_periods_end_on_first_day_of_next_period(hamta):
    full = hamta.perioder(2025, 2025, sample=0)
    assert full[0] == ("2025-01-01", "2025-02-01", "2025-01")
    assert full[-1] == ("2025-12-01", "2026-01-01", "2025-12")
    assert len(full) == 12
    assert hamta.perioder(2024, 2024, sample=50) == [("2024-01-01", "2025-01-01", "2024")]


def test_ssif_recoding(bygg):
    namn = {"3": "Med", "302": "Klinisk", "301": "Grund", "303": "Hälsa", "30215": "Psykiatri",
            "30116": "Epidemiologi", "30311": "Folkhälsa", "10106": "Statistik", "1": "Nat", "101": "Mat"}
    nyckel = {"30210": {"30215"}, "30302": {"30116", "30311"}, "10699": {"30116", "10106"}}
    assert bygg.omkoda("30215", namn, nyckel) == ("30215", "302", "3", False)     # already SSIF 2025
    assert bygg.omkoda("30210", namn, nyckel) == ("30215", "302", "3", True)      # one-to-one
    assert bygg.omkoda("30302", namn, nyckel) == (None, "303", "3", True)         # split, own group kept
    assert bygg.omkoda("10699", namn, nyckel) == (None, None, "1", True)          # split, no common group
    assert bygg.omkoda(None, namn, nyckel) == (None, None, None, False)


@pytest.mark.parametrize("fin,form,utlysning,vantat", [
    ("VR", "Projektbidrag", "Forskningsbidrag Stora utlysningen 2025 (Medicin och hälsa)", "projekt_oppen"),
    ("VR", "Projektbidrag", "Projektbidrag inom coronavirus och covid-19 (Vetenskapsrådet)", "projekt_riktad"),
    ("FORTE", "Projektbidrag", "Projektbidrag 2025", "projekt_oppen"),
    ("FORTE", "Projekt", "Forskningsprojekt 2019", "projekt_oppen"),
    ("FORTE", "Projektbidrag", "Psykisk ohälsa och suicidprevention 2023", "projekt_riktad"),
    ("FORMAS", "Forskningsprojekt", "Årliga öppna utlysningen 2021\n", "projekt_oppen"),
    ("FORMAS", "Forskningsprojekt", "Extremväder 2023", "projekt_riktad"),
    ("FORMAS", "[Inaktiv] Forskare tidigt i karriären", "Årliga öppna 2018", "karriar_tidig"),
    ("VR", "Etableringsbidrag", "Etableringsbidrag 2024", "karriar_tidig"),
    ("VR", "Konsolideringsbidrag", "x", "karriar_mellan"),
    ("VR", "Internationell postdok", "x", "karriar_postdok"),
    ("VR", "Rådsprofessor", "x", "karriar_senior"),
    ("FORTE", "Programbidrag 2016", "x", "miljo"),
    ("VR", "Bidrag till anställning som forskare på halvtid i klinisk miljö \r\n", "x", "karriar_mellan"),
    ("VINNOVA", None, "x", "vinnova"),
    ("VR", "Något helt nytt", "x", "okand"),
])
def test_grant_type(bygg, fin, form, utlysning, vantat):
    kat, oppna = bygg.ladda_bidragstyper()
    assert bygg.bidragstyp(fin, form, utlysning, kat, oppna)[0] == vantat


# Byar is accurate from about 5 observed grants; below that its lower limit is too low (conservative).
@pytest.mark.parametrize("o,e", [(0, 3.0), (5, 4.0), (10, 8.0), (21, 37.78), (504, 439.26), (1662, 1569.64)])
def test_byar_close_to_exact_poisson(exportera, o, e):
    from scipy.stats import chi2
    lo, hi = exportera.byar(o, e)
    ex_lo = 0.0 if o == 0 else chi2.ppf(0.025, 2 * o) / 2
    ex_hi = chi2.ppf(0.975, 2 * (o + 1)) / 2
    assert lo * e == pytest.approx(ex_lo, rel=0.02, abs=1e-6)
    assert hi * e == pytest.approx(ex_hi, rel=0.02)
