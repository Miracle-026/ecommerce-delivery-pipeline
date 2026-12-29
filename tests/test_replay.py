"""The replay against a real Postgres, using invented rows."""

import threading
import time
from datetime import date

import pytest

from delay_ews.ingest import replay as rp
from delay_ews.ingest.load import TABLE_KEYS, Counts, upsert

pytestmark = pytest.mark.integration


def contents(conn):
    """Every row of every raw table, with xmin: the id of the transaction that wrote the row.

    Comparing xmin as well proves that a rerun wrote nothing, not even the same values.
    """
    return {
        table: conn.execute(f"SELECT xmin::text, t.* FROM raw.{table} t ORDER BY 2, 3").fetchall()
        for table in TABLE_KEYS
    }


def values(conn):
    """The same rows without xmin, to compare two different routes to one date."""
    return {table: [row[1:] for row in rows] for table, rows in contents(conn).items()}


def runs(conn):
    return conn.execute(
        """
        SELECT as_of_date, status, rows_inserted, rows_updated, rows_unchanged
        FROM ops.pipeline_runs ORDER BY run_id
        """
    ).fetchall()


def test_first_run_loads_history_then_moves_one_day(database, data_dir):
    rp.replay(data_dir=data_dir)
    rp.replay(data_dir=data_dir)
    # Day 1: 4 orders, 4 items, 4 customers, 2 sellers, 2 products, 2 postcodes.
    # Day 2: "new" arrives with 1 item and 1 customer, and "stuck" is approved.
    assert runs(database) == [
        (date(2018, 5, 31), "success", 18, 0, 0),
        (date(2018, 6, 1), "success", 3, 1, 17),
    ]


def test_same_date_twice_changes_nothing(database, data_dir):
    rp.replay(as_of=date(2018, 6, 3), data_dir=data_dir)
    before = contents(database)
    rp.replay(as_of=date(2018, 6, 3), data_dir=data_dir)
    assert contents(database) == before
    assert runs(database)[1][2:4] == (0, 0)


def test_earlier_date_after_later_changes_nothing(database, data_dir):
    rp.replay(as_of=date(2018, 6, 5), data_dir=data_dir)
    before = contents(database)
    rp.replay(as_of=date(2018, 6, 1), data_dir=data_dir)
    assert contents(database) == before
    assert rp.current_date(database) == date(2018, 6, 5)


def test_day_by_day_equals_one_jump(database, data_dir):
    rp.replay(days=7, data_dir=data_dir)  # 31 May to 6 June
    assert rp.current_date(database) == date(2018, 6, 6)
    day_by_day = values(database)

    tables = ", ".join(f"raw.{table}" for table in TABLE_KEYS)
    database.execute(f"TRUNCATE {tables}, ops.pipeline_runs")
    rp.replay(as_of=date(2018, 6, 6), data_dir=data_dir)
    assert values(database) == day_by_day


def test_upsert_never_empties_a_filled_value(database, files):
    later = rp.known_as_of(files, date(2018, 6, 2))["orders"].query("order_id == 'on_time'")
    without_delivery = later.assign(order_delivered_customer_date=None)
    with database.transaction():
        upsert(database, "orders", later)
    with database.transaction():
        assert upsert(database, "orders", without_delivery) == Counts(unchanged=1)
    query = "SELECT order_delivered_customer_date IS NOT NULL FROM raw.orders"
    assert database.execute(query).fetchone() == (True,)


def test_after_the_history_ends_runs_succeed_with_no_changes(database, data_dir):
    rp.replay(as_of=date(2018, 10, 31), data_dir=data_dir)
    rp.replay(data_dir=data_dir)
    assert runs(database)[1][:4] == (date(2018, 11, 1), "success", 0, 0)


def test_failed_run_is_logged_and_leaves_no_partial_data(database, data_dir, monkeypatch):
    rp.replay(data_dir=data_dir)
    before = contents(database)

    def fail_on_items(conn, table, rows):
        if table == "order_items":
            raise RuntimeError("forced failure")
        return upsert(conn, table, rows)

    # Customers and orders are written before the failure, so they must be rolled back.
    with monkeypatch.context() as patch, pytest.raises(RuntimeError, match="forced failure"):
        patch.setattr(rp, "upsert", fail_on_items)
        rp.replay(data_dir=data_dir)
    assert contents(database) == before
    assert runs(database)[1][:2] == (date(2018, 6, 1), "failed")
    error = database.execute("SELECT error FROM ops.pipeline_runs WHERE status = 'failed'")
    assert error.fetchone() == ("RuntimeError: forced failure",)

    # The clock did not move, so the next run tries the same day again.
    rp.replay(data_dir=data_dir)
    assert runs(database)[2][:2] == (date(2018, 6, 1), "success")


def test_missing_files_are_logged_as_a_failed_run(database, tmp_path):
    with pytest.raises(FileNotFoundError):
        rp.replay(data_dir=tmp_path)
    assert runs(database)[0][1] == "failed"


def test_killed_run_is_marked_failed_by_the_next_one(database, data_dir):
    database.execute(
        "INSERT INTO ops.pipeline_runs (as_of_date, status) VALUES ('2018-05-31', 'running')"
    )
    rp.replay(data_dir=data_dir)
    assert [row[1] for row in runs(database)] == ["failed", "success"]


def test_overlapping_run_waits_for_the_first(database, data_dir):
    database.execute("SELECT pg_advisory_lock(%s)", (rp.LOCK_ID,))
    second = threading.Thread(target=rp.replay, kwargs={"data_dir": data_dir})
    second.start()
    time.sleep(1)
    assert second.is_alive()
    assert runs(database) == []

    database.execute("SELECT pg_advisory_unlock(%s)", (rp.LOCK_ID,))
    second.join(timeout=20)
    assert [row[1] for row in runs(database)] == ["success"]
