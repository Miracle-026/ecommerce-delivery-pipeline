"""The dbt models, built from invented rows in a real Postgres."""

from datetime import date, datetime, time

import pytest

from delay_ews.ingest.replay import replay
from delay_ews.labels import is_late
from delay_ews.warehouse import dbt_env, run_dbt


def test_dbt_gets_its_connection_from_the_database_url():
    env = dbt_env("postgresql://me:secret@db.example:6543/shop?sslmode=require")
    assert env == {
        "DBT_HOST": "db.example",
        "DBT_PORT": "6543",
        "DBT_USER": "me",
        "DBT_ENV_SECRET_PASSWORD": "secret",
        "DBT_DBNAME": "shop",
        "DBT_SSLMODE": "require",
    }


@pytest.mark.integration
def test_every_model_builds_and_passes_its_tests(database, data_dir):
    replay(as_of=date(2018, 6, 6), data_dir=data_dir)
    assert run_dbt("build") == 0

    products = database.execute(
        "SELECT product_id, product_category, volume_cm3 FROM staging.stg_products ORDER BY 1"
    ).fetchall()
    assert products == [("p1", "perfumery", 2240), ("p2", "unknown", 3000)]


@pytest.mark.integration
def test_late_label_matches_the_python_reference(database, data_dir):
    replay(as_of=date(2018, 6, 6), data_dir=data_dir)
    # Delivered in the afternoon of the estimated day, so on time. Comparing times fails this.
    database.execute(
        """
        UPDATE raw.orders SET order_delivered_customer_date = '2018-06-20 15:00'
        WHERE order_id = 'new'
        """
    )
    assert run_dbt("build") == 0

    rows = database.execute(
        "SELECT order_id, delivered_at, estimated_date, is_late, outcome_known_at "
        "FROM marts.fct_orders"
    ).fetchall()
    for _, delivered_at, estimated_date, late, _ in rows:
        assert late == is_late(delivered_at, datetime.combine(estimated_date, time.min))

    outcomes = {row[0]: row[3:] for row in rows}
    assert outcomes == {
        "on_time": (False, datetime(2018, 6, 2, 15)),  # known at delivery
        "new": (False, datetime(2018, 6, 20, 15)),
        "late": (True, datetime(2018, 6, 3)),  # known before it arrived on 5 June
        "stuck": (None, datetime(2018, 6, 5)),  # never arrived, so late but without a label
        "canceled": (None, None),  # never counts
    }


@pytest.mark.integration
def test_freshness_fails_when_the_last_success_is_old(database, data_dir):
    replay(data_dir=data_dir)
    assert run_dbt("source", "freshness") == 0

    database.execute("UPDATE ops.pipeline_runs SET finished_at = now() - interval '3 days'")
    # A failed run today must not hide the old success.
    database.execute(
        "INSERT INTO ops.pipeline_runs (as_of_date, status, finished_at) "
        "VALUES ('2018-06-01', 'failed', now())"
    )
    assert run_dbt("source", "freshness") == 1


@pytest.mark.integration
def test_weekly_monitoring_worked_out_by_hand(database, data_dir):
    replay(as_of=date(2018, 6, 3), data_dir=data_dir)
    assert run_dbt("build") == 0
    for order_id, probability in [("late", 0.2), ("canceled", 0.9), ("stuck", 0.3), ("new", 0.1)]:
        database.execute(
            "INSERT INTO marts.order_risk_predictions VALUES (%s, 'v1', %s, false, '2018-06-03')",
            (order_id, probability),
        )
    query = """
        SELECT week_start, orders, delivered_orders, late_orders, overdue_orders, open_orders,
            predicted_late_rate, actual_late_rate, top10_lift, is_settled
        FROM marts.risk_by_week ORDER BY week_start
    """
    # On 3 June "late" is one day past its promise. The other two can still arrive on time.
    assert database.execute(query).fetchall() == [
        (date(2018, 5, 21), 1, 0, 0, 1, 0, None, None, None, True),
        (date(2018, 5, 28), 2, 0, 0, 0, 2, None, None, None, False),
    ]

    replay(as_of=date(2018, 6, 6), data_dir=data_dir)
    assert run_dbt("run") == 0
    # "late" and "new" have arrived. "stuck" is overdue. "canceled" never counts.
    assert database.execute(query).fetchall() == [
        (date(2018, 5, 21), 1, 1, 1, 0, 0, 0.2, 1.0, 1.0, True),
        (date(2018, 5, 28), 2, 1, 0, 1, 0, 0.1, 0.0, None, True),
    ]
