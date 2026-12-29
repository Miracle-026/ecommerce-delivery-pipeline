"""The replay rules, tested without a database."""

from datetime import date

import pytest

from delay_ews.ingest.replay import known_as_of


def order_on(files, order_id, day):
    orders = known_as_of(files, day)["orders"].set_index("order_id")
    return orders.loc[order_id]


def test_orders_appear_on_their_purchase_date(files):
    # "stuck" is placed one second before midnight and "new" exactly at midnight.
    assert "stuck" in set(known_as_of(files, date(2018, 5, 31))["orders"]["order_id"])
    assert "new" not in set(known_as_of(files, date(2018, 5, 31))["orders"]["order_id"])
    assert "new" in set(known_as_of(files, date(2018, 6, 1))["orders"]["order_id"])


def test_items_and_customers_arrive_with_their_order(files):
    known = known_as_of(files, date(2018, 5, 31))
    assert set(known["order_items"]["order_id"]) == {"on_time", "late", "stuck"}
    assert set(known["customers"]["customer_id"]) == {"c1", "c2", "c3", "c4"}


@pytest.mark.parametrize(
    ("order_id", "day", "status"),
    [
        ("stuck", date(2018, 5, 31), "created"),
        ("stuck", date(2018, 6, 3), "approved"),
        ("stuck", date(2018, 6, 4), "processing"),  # the estimated date has passed
        ("on_time", date(2018, 6, 1), "shipped"),
        ("on_time", date(2018, 6, 2), "delivered"),
        ("canceled", date(2018, 6, 2), "approved"),
        ("canceled", date(2018, 6, 3), "canceled"),
        # Past its estimated date but not delivered yet, so it must not say "delivered".
        ("late", date(2018, 6, 4), "shipped"),
        ("late", date(2018, 6, 5), "delivered"),
    ],
)
def test_status_uses_only_what_is_known(files, order_id, day, status):
    assert order_on(files, order_id, day)["order_status"] == status


def test_future_event_times_are_hidden(files):
    before = order_on(files, "on_time", date(2018, 6, 1))
    assert before.isna()["order_delivered_customer_date"]
    after = order_on(files, "on_time", date(2018, 6, 2))
    assert str(after["order_delivered_customer_date"]) == "2018-06-02 15:00:00"


def test_reviews_appear_when_answered_not_when_sent(files):
    assert "r2" not in set(known_as_of(files, date(2018, 6, 5))["order_reviews"]["review_id"])
    assert "r2" in set(known_as_of(files, date(2018, 6, 6))["order_reviews"]["review_id"])


def test_postcodes_are_text_and_use_points_inside_brazil(files):
    points = files["geolocation"].set_index("geolocation_zip_code_prefix")
    assert tuple(points.loc["01037"]) == (-23.55, -46.65)
    assert tuple(points.loc["20000"]) == (-22.9, -43.2)


def test_only_empty_cells_are_missing(files):
    messages = files["order_reviews"]["review_comment_message"]
    assert messages[0] == "NA"
    assert messages.isna()[1]
