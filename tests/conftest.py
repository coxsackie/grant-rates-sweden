"""Shared helpers for the tests. Scripts have names starting with digits, so they are loaded by path."""
import importlib.util
from pathlib import Path

import duckdb
import pytest

PROJEKT = Path(__file__).resolve().parents[1]
DB = PROJEKT.parent / "anslag-privat" / "db" / "anslag.duckdb"


def ladda(namn):
    spec = importlib.util.spec_from_file_location(namn.replace(".py", ""), PROJEKT / "src" / namn)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def hamta():
    return ladda("01_hamta.py")


@pytest.fixture(scope="session")
def bygg():
    return ladda("02_bygg_databas.py")


@pytest.fixture(scope="session")
def analys():
    return ladda("04_analys.py")


@pytest.fixture(scope="session")
def con():
    if not DB.exists():
        pytest.skip("no local database (run the pipeline first)")
    c = duckdb.connect(str(DB), read_only=True)
    yield c
    c.close()


@pytest.fixture(scope="session")
def exportera():
    return ladda("05_exportera.py")
