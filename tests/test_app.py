"""Run the real pages without a browser, against invented orders."""

from datetime import date
from pathlib import Path

import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from delay_ews.ingest.replay import replay
from delay_ews.warehouse import run_dbt

APP = Path(__file__).parents[1] / "app" / "streamlit_app.py"
PAGES = ["overview.py"]


@pytest.fixture(autouse=True)
def empty_cache():
    """Tests use different databases, so one must not see another's saved answers."""
    st.cache_data.clear()


def open_page(name: str) -> AppTest:
    app = AppTest.from_file(APP, default_timeout=60).run()
    return app if name == "overview.py" else app.switch_page(name).run()


@pytest.mark.parametrize("page", PAGES)
def test_an_unreachable_database_shows_a_clear_message(monkeypatch, page):
    secret_address = "postgresql://me:hunter2@127.0.0.1:1/shop"  # nothing listens on port 1
    monkeypatch.setenv("DATABASE_URL", secret_address)
    app = open_page(page)
    assert not app.exception
    assert "database cannot be reached" in app.error[0].value
    assert "hunter2" not in str(app) and "127.0.0.1" not in str(app)


@pytest.mark.integration
@pytest.mark.parametrize("page", PAGES)
def test_an_empty_database_shows_a_clear_message(database, page):
    app = open_page(page)
    assert not app.exception
    assert "still empty" in app.warning[0].value


@pytest.mark.integration
def test_overview_counts_late_orders(database, data_dir):
    replay(as_of=date(2018, 6, 6), data_dir=data_dir)
    assert run_dbt("build") == 0
    app = open_page("overview.py")
    assert not app.exception
    shown = {metric.label: metric.value for metric in app.metric}
    # Delivered: on_time, late and new. Overdue: stuck.
    assert shown == {"On time": "66.7%", "Delivered late": "1 of 3", "Overdue now": "1"}
    # "late" went from RJ to RJ, as did "new": 1 late, against 2 x 1/3 expected.
    routes = app.dataframe[0].value
    assert routes["name"][0] == "RJ to RJ"
    assert routes["above_expected"][0] == pytest.approx(1 / 3)
