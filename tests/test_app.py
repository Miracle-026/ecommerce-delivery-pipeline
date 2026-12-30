"""Run the real pages without a browser, against invented orders."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
import streamlit as st
from streamlit.testing.v1 import AppTest

from delay_ews.ingest.replay import replay
from delay_ews.model import score
from delay_ews.reviews import topics
from delay_ews.warehouse import run_dbt

APP = Path(__file__).parents[1] / "app" / "streamlit_app.py"
PAGES = ["overview.py", "risk.py", "costs.py", "monitoring.py", "complaints.py"]


@pytest.fixture(autouse=True)
def empty_cache():
    """Tests use different databases, so one must not see another's saved answers."""
    st.cache_data.clear()


@pytest.fixture(autouse=True)
def reviews_are_sorted(monkeypatch):
    """Show the Complaints page, whether or not the real seed has rows yet."""
    monkeypatch.setattr(topics, "has_topics", lambda: True)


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


@pytest.fixture
def scored_database(database, data_dir):
    """The database as the daily job leaves it on 6 June 2018."""
    replay(as_of=date(2018, 6, 6), data_dir=data_dir)
    assert run_dbt("build") == 0
    score.main()
    return database


@pytest.mark.integration
def test_overview_counts_late_orders(scored_database):
    app = open_page("overview.py")
    assert not app.exception
    shown = {metric.label: metric.value for metric in app.metric}
    # Delivered: on_time, late and new. Overdue: stuck.
    assert shown == {"On time": "66.7%", "Delivered late": "1 of 3", "Overdue now": "1"}
    # "late" went from RJ to RJ, as did "new": 1 late, against 2 x 1/3 expected.
    routes = app.dataframe[0].value
    assert routes["name"][0] == "RJ to RJ"
    assert routes["above_expected"][0] == pytest.approx(1 / 3)


@pytest.mark.integration
def test_risk_page_explains_and_rescores_an_order(scored_database):
    app = open_page("risk.py")
    assert "not the percentages" in app.warning[0].value
    assert "No scored orders match" in app.info[0].value  # the only one has arrived

    app.toggle[0].set_value(False).run()
    assert not app.exception
    assert list(app.dataframe[0].value["order_id"]) == ["new"]

    before = app.dataframe[0].value["probability"][0]
    window = next(box for box in app.number_input if box.label.startswith("Promised window"))
    window.set_value(3)
    app.button[0].click().run()
    assert not app.exception
    assert float(app.metric[0].value.rstrip("%")) / 100 > before  # a shorter promise is riskier


@pytest.mark.integration
def test_cost_page_repeats_the_published_figures(scored_database):
    published = pd.read_csv(APP.parents[1] / "reports" / "break_even.csv")
    published = published[
        (published["action"] == "message the customer early") & (published["late_cost"] == 25)
    ].set_index("period")
    app = open_page("costs.py")
    assert not app.exception
    shown = app.dataframe[0].value.set_index("period").astype(float)
    for period, row in published.iterrows():
        # The page uses scores rounded to four digits, so allow a tiny difference.
        assert shown["net"][period] == pytest.approx(row["net_value"], abs=0.5)
        assert shown["recall"][period] == pytest.approx(100 * row["recall"], abs=0.1)
        assert shown["everyone"][period] == pytest.approx(row["net_value_if_everyone"], abs=0.01)


@pytest.mark.integration
def test_cost_page_says_when_acting_can_never_pay(scored_database):
    app = open_page("costs.py")
    app.slider[1].set_value(20.0).run()  # costs 20, avoids 15% of 25
    assert "can never pay" in app.info[0].value
    assert (app.dataframe[0].value["net"] == 0).all()


@pytest.mark.integration
def test_monitoring_waits_for_outcomes_and_hides_error_texts(scored_database):
    scored_database.execute(
        "INSERT INTO ops.pipeline_runs (as_of_date, status, finished_at, error) "
        "VALUES ('2018-06-07', 'failed', now(), 'could not reach secret-host')"
    )
    app = open_page("monitoring.py")
    assert not app.exception
    assert list(app.dataframe[-1].value["status"]) == ["failed", "success"]
    assert "secret-host" not in str(app)


@pytest.mark.integration
def test_complaints_page_counts_topics_by_route(scored_database):
    # The seed in Git may be empty, so sort the invented reviews here.
    scored_database.execute("UPDATE marts.fct_reviews SET topic = NULL")
    app = open_page("complaints.py")
    assert not app.exception
    assert "No sorted complaints" in app.info[0].value

    scored_database.execute("UPDATE marts.fct_reviews SET topic = 'late' WHERE review_id = 'r2'")
    st.cache_data.clear()
    app = open_page("complaints.py")
    assert not app.exception
    shown = {metric.label: metric.value for metric in app.metric}
    assert shown == {"Complaints": "1", "Most common": "Late or not received", "Its share": "100%"}
    assert "100% of them came after" in app.caption[0].value
    # Three reviews, one complaint. RJ to RJ has two of the reviews: 1 against 2 x 1/3 expected.
    routes = app.dataframe[0].value
    assert list(routes["name"]) == ["RJ to RJ"]
    assert routes["above_expected"][0] == pytest.approx(1 / 3)


@pytest.mark.integration
def test_reviews_appear_only_once_the_replay_reaches_them(scored_database):
    count = "SELECT count(*) FROM marts.fct_reviews"
    # r1 covers two orders and r2 one, answered by 6 June.
    assert scored_database.execute(count).fetchone()[0] == 3
