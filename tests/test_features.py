"""The model inputs, and the proof that they never use the future."""

import random
from datetime import date, datetime, timedelta
from math import asin, cos, radians, sin, sqrt

import pytest

from delay_ews.ingest.replay import replay
from delay_ews.warehouse import run_dbt

pytestmark = pytest.mark.integration


def write_orders(data_dir, orders):
    """Replace the invented orders. Each is (id, seller, bought, delivered, estimated, status)."""
    order_lines, item_lines, customer_lines = [], [], []
    for name, seller, bought, delivered, estimated, status in orders:
        order_lines.append(
            f"{name},c_{name},{status},{bought},{bought},{bought},{delivered or ''},"
            f"{estimated} 00:00:00"
        )
        item_lines.append(f"{name},1,p1,{seller},{bought},50.00,10.00")
        customer_lines.append(f"c_{name},u_{name},20000,rio de janeiro,RJ")
    for table, lines in {
        "orders": order_lines,
        "order_items": item_lines,
        "customers": customer_lines,
    }.items():
        path = data_dir / f"olist_{table}_dataset.csv"
        header = path.read_text().splitlines()[0]
        path.write_text("\n".join([header, *lines]) + "\n")

    reviews = data_dir / "olist_order_reviews_dataset.csv"
    reviews.write_text(reviews.read_text().splitlines()[0] + "\n")


def test_seller_history_worked_out_by_hand(database, data_dir):
    write_orders(
        data_dir,
        [
            # The order we score, bought from s1 at noon on 10 March.
            ("scored", "s1", "2018-03-10 12:00:00", None, "2018-03-30", "shipped"),
            # Counts, on time.
            ("a", "s1", "2018-02-20 09:00:00", "2018-03-05 10:00:00", "2018-03-08", "delivered"),
            # Counts as late: still missing when 6 March ended, though it arrived on 12 March.
            ("b", "s1", "2018-02-20 09:00:00", "2018-03-12 10:00:00", "2018-03-06", "delivered"),
            # Does not count: delivered three hours after the purchase.
            ("c", "s1", "2018-02-20 09:00:00", "2018-03-10 15:00:00", "2018-03-15", "delivered"),
            # Does not count: it will be late, but nobody knows that yet.
            ("d", "s1", "2018-03-01 09:00:00", "2018-03-25 10:00:00", "2018-03-20", "delivered"),
            # Never counts.
            ("e", "s1", "2018-02-01 09:00:00", None, "2018-03-04", "canceled"),
            # Another seller: counts only towards the platform.
            ("f", "s2", "2018-02-20 09:00:00", "2018-03-02 10:00:00", "2018-03-20", "delivered"),
        ],
    )
    replay(as_of=date(2018, 4, 30), data_dir=data_dir)
    assert run_dbt("build") == 0

    orders, rate = database.execute(
        "SELECT seller_prior_orders, seller_prior_late_rate FROM marts.ml_features "
        "WHERE order_id = 'scored'"
    ).fetchone()
    assert orders == 2  # a and b
    platform_rate = 1 / 3  # b was late, out of a, b and f
    assert rate == pytest.approx((1 + 20 * platform_rate) / (2 + 20))


def test_recent_history_worked_out_by_hand(database, data_dir):
    write_orders(
        data_dir,
        [
            ("scored", "s1", "2018-03-10 12:00:00", None, "2018-03-30", "shipped"),
            # Known inside the last 14 days: one on time, one late.
            ("a", "s1", "2018-02-20 09:00:00", "2018-03-05 10:00:00", "2018-03-08", "delivered"),
            ("b", "s1", "2018-02-20 09:00:00", "2018-03-12 10:00:00", "2018-03-06", "delivered"),
            # Known 23 days ago: outside 14 days, inside 30.
            ("c", "s2", "2018-02-01 09:00:00", "2018-02-15 10:00:00", "2018-02-20", "delivered"),
            # Known 38 days ago: outside both.
            ("d", "s2", "2018-01-05 09:00:00", "2018-01-31 10:00:00", "2018-01-20", "delivered"),
            # Still open at the purchase. Nobody knows yet that "f" will be canceled.
            ("e", "s1", "2018-03-01 09:00:00", "2018-03-10 15:00:00", "2018-03-20", "delivered"),
            ("f", "s1", "2018-03-01 09:00:00", None, "2018-03-20", "canceled"),
            # Open, but at another seller.
            ("g", "s2", "2018-03-01 09:00:00", "2018-03-15 15:00:00", "2018-03-20", "delivered"),
        ],
    )
    replay(as_of=date(2018, 4, 30), data_dir=data_dir)
    assert run_dbt("build") == 0

    platform, state, open_orders = database.execute(
        "SELECT platform_late_14d, state_late_30d, seller_open_orders "
        "FROM staging.int_recent_history WHERE order_id = 'scored'"
    ).fetchone()
    assert platform == pytest.approx(1 / 2)  # a and b
    assert state == pytest.approx((1 + 20 * 1 / 2) / (3 + 20))  # a, b and c, one of them late
    assert open_orders == 2  # e and f


def test_features_do_not_change_when_the_future_arrives(database, data_dir):
    """Build the features on 31 March and again at the end. Old rows must be identical."""
    rng = random.Random(7)
    orders = []
    for number in range(300):
        bought = datetime(2018, 1, 1) + timedelta(minutes=rng.randrange(120 * 24 * 60))
        delivered = bought + timedelta(hours=rng.randrange(48, 25 * 24))
        estimated = (bought + timedelta(days=rng.randrange(8, 20))).date()
        status = rng.choices(["delivered", "canceled", "shipped"], [90, 5, 5])[0]
        orders.append(
            (
                f"o{number}",
                rng.choice(["s1", "s2"]),
                bought,
                delivered if status == "delivered" else None,
                estimated,
                status,
            )
        )
    write_orders(data_dir, orders)
    query = "SELECT * FROM marts.ml_features ORDER BY order_id"

    replay(as_of=date(2018, 3, 31), data_dir=data_dir)
    assert run_dbt("build") == 0
    before = database.execute(query).fetchall()

    replay(as_of=date(2018, 6, 30), data_dir=data_dir)
    assert run_dbt("build") == 0
    after = {row[0]: row for row in database.execute(query)}

    assert 0 < len(before) < len(after) == 300
    for row in before:
        assert after[row[0]] == row


def test_order_features(database, data_dir):
    # A second, cheaper item from another seller. Its distance is longer, but p1 stays "main".
    with (data_dir / "olist_order_items_dataset.csv").open("a") as items:
        items.write("on_time,3,p2,s2,2018-05-24 10:00:00,10.00,5.00\n")
    # A seller whose postcode has no known point.
    sellers = data_dir / "olist_sellers_dataset.csv"
    sellers.write_text(sellers.read_text() + "s3,99999,nowhere,SP\n")
    with (data_dir / "olist_order_items_dataset.csv").open("a") as items:
        items.write("canceled,1,p1,s3,2018-05-30 10:00:00,58.90,13.29\n")
    replay(as_of=date(2018, 6, 6), data_dir=data_dir)
    assert run_dbt("build") == 0

    query = """
        SELECT promised_days, distance_km, customer_state, seller_state, same_state,
            item_count, seller_count, total_price, total_freight, total_weight_g,
            product_category, purchase_weekday, purchase_hour
        FROM marts.ml_features WHERE order_id = %s
    """
    row = database.execute(query, ("on_time",)).fetchone()
    # c1 is in Sao Paulo at (-23.55, -46.65), s2 in Rio at (-22.9, -43.2).
    height = sin(radians(0.65) / 2) ** 2
    width = cos(radians(-23.55)) * cos(radians(-22.9)) * sin(radians(3.45) / 2) ** 2
    assert row[1] == pytest.approx(2 * 6371 * asin(sqrt(height + width)))
    assert row[0] == 21  # 20 May to 10 June
    assert row[2:7] == ("SP", "SP", True, 3, 2)
    assert row[7:9] == pytest.approx((127.80, 31.58))
    assert row[9:] == (750, "perfumery", 7, 10)  # Sunday at 10:00

    assert database.execute(query, ("canceled",)).fetchone()[1] is None  # unknown, not zero
