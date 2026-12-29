"""Move the simulated clock forward and load what became known.

The clock is the latest as-of date with a successful run in ops.pipeline_runs.
An empty database starts with everything known at the end of 31 May 2018.
"""

import argparse
import logging
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import psycopg

from delay_ews.db import connect
from delay_ews.ingest.download import DATA_DIR
from delay_ews.ingest.load import TABLE_KEYS, Counts, read_files, upsert

logger = logging.getLogger(__name__)

FIRST_AS_OF = date(2018, 5, 31)
LOCK_ID = 20180531  # any fixed number works, as long as every run uses the same one

# In the order they happen, with the status an order has once each one is known.
STATUS_AFTER = {
    "order_approved_at": "approved",
    "order_delivered_carrier_date": "shipped",
    "order_delivered_customer_date": "delivered",
}


def known_as_of(files: dict[str, pd.DataFrame], as_of: date) -> dict[str, pd.DataFrame]:
    """Return the rows and values that were known at the end of the as-of date."""
    cutoff = pd.Timestamp(as_of) + pd.Timedelta(days=1)

    orders = files["orders"]
    orders = orders[orders["order_purchase_timestamp"] < cutoff].copy()

    # A late order must not reveal early that it will be delivered. So only orders that end
    # another way, or have no delivery date at all, take the file's status when the
    # estimated date passes.
    never_delivered = orders["order_delivered_customer_date"].isna()
    ended_another_way = orders["order_status"] != "delivered"
    estimate_passed = orders["order_estimated_delivery_date"] < cutoff
    is_final = estimate_passed & (ended_another_way | never_delivered)

    status = pd.Series("created", index=orders.index)
    for column, status_after in STATUS_AFTER.items():
        orders[column] = orders[column].where(orders[column] < cutoff)  # hide the future
        status = status.mask(orders[column].notna(), status_after)
    orders["order_status"] = orders["order_status"].where(is_final, status)

    items = files["order_items"]
    customers = files["customers"]
    reviews = files["order_reviews"]
    return {
        **files,  # sellers, products and geolocation do not change over time
        "orders": orders,
        "order_items": items[items["order_id"].isin(orders["order_id"])],
        "customers": customers[customers["customer_id"].isin(orders["customer_id"])],
        # A score exists once the customer answers, not when the survey is sent.
        "order_reviews": reviews[
            reviews["order_id"].isin(orders["order_id"])
            & (reviews["review_answer_timestamp"] < cutoff)
        ],
    }


def current_date(conn: psycopg.Connection) -> date | None:
    """Return the simulated date the database has reached, or None if nothing is loaded."""
    query = "SELECT max(as_of_date) FROM ops.pipeline_runs WHERE status = 'success'"
    return conn.execute(query).fetchone()[0]


def load_day(conn: psycopg.Connection, as_of: date, data_dir: Path) -> Counts:
    """Bring every raw table up to the as-of date."""
    reached = current_date(conn)
    if reached and as_of < reached:
        logger.info("nothing to do as_of=%s already_at=%s", as_of, reached)
        return Counts()

    total = Counts()
    known = known_as_of(read_files(data_dir), as_of)
    for table in TABLE_KEYS:
        counts = upsert(conn, table, known[table])
        logger.info(
            "loaded table=%s inserted=%d updated=%d unchanged=%d",
            table,
            counts.inserted,
            counts.updated,
            counts.unchanged,
        )
        total += counts
    return total


def run(conn: psycopg.Connection, as_of: date, data_dir: Path) -> Counts:
    """Load one as-of date and record the run, whether it works or fails.

    The connection must be in autocommit mode. The "running" row is then saved at once
    and survives the rollback of a failed load.
    """
    run_id = conn.execute(
        """
        INSERT INTO ops.pipeline_runs (as_of_date, status)
        VALUES (%s, 'running')
        RETURNING run_id
        """,
        (as_of,),
    ).fetchone()[0]
    try:
        # All tables and the success mark are saved together, or none of them are.
        with conn.transaction():
            counts = load_day(conn, as_of, data_dir)
            conn.execute(
                """
                UPDATE ops.pipeline_runs
                SET status = 'success', finished_at = clock_timestamp(),
                    rows_inserted = %s, rows_updated = %s, rows_unchanged = %s
                WHERE run_id = %s
                """,
                (counts.inserted, counts.updated, counts.unchanged, run_id),
            )
    except Exception as error:
        mark_failed(conn, f"{type(error).__name__}: {error}", run_id)
        logger.error("run failed run_id=%d as_of=%s", run_id, as_of)
        raise
    logger.info(
        "run succeeded run_id=%d as_of=%s inserted=%d updated=%d unchanged=%d",
        run_id,
        as_of,
        counts.inserted,
        counts.updated,
        counts.unchanged,
    )
    return counts


def mark_failed(conn: psycopg.Connection, error: str, run_id: int | None = None) -> None:
    """Mark one run as failed, or every run still marked running if no run_id is given."""
    conn.execute(
        """
        UPDATE ops.pipeline_runs
        SET status = 'failed', finished_at = clock_timestamp(), error = %(error)s
        WHERE status = 'running' AND (%(run_id)s::bigint IS NULL OR run_id = %(run_id)s)
        """,
        {"error": error, "run_id": run_id},
    )


def replay(as_of: date | None = None, days: int = 1, data_dir: Path = DATA_DIR) -> None:
    """Load one given date, or move the clock forward by a number of days."""
    with connect() as conn:
        conn.autocommit = True
        # Only one replay at a time. A second one waits here until the first disconnects.
        conn.execute("SELECT pg_advisory_lock(%s)", (LOCK_ID,))
        # We hold the lock, so a run still marked running was killed part-way.
        mark_failed(conn, "Interrupted before it finished")

        if as_of:
            run(conn, as_of, data_dir)
            return
        for _ in range(days):
            reached = current_date(conn)
            run(conn, reached + timedelta(days=1) if reached else FIRST_AS_OF, data_dir)


def positive(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--as-of", type=date.fromisoformat, help="load up to this date in one run")
    choice.add_argument("--days", type=positive, default=1, help="days to move forward, default 1")
    args = parser.parse_args()
    replay(args.as_of, args.days)
