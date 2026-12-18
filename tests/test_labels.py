from datetime import datetime

from delay_ews.labels import is_late

# Olist stores every estimated delivery date as midnight.
estimated = datetime(2018, 3, 10, 0, 0, 0)


def test_delivered_before_estimate_is_not_late():
    assert is_late(datetime(2018, 3, 8, 14, 30), estimated) is False


def test_delivered_same_day_afternoon_is_not_late():
    # Later than 00:00 on the estimated day, but still same calendar day.
    assert is_late(datetime(2018, 3, 10, 15, 45), estimated) is False


def test_delivered_next_day_is_late():
    assert is_late(datetime(2018, 3, 11, 0, 5), estimated) is True


def test_undelivered_order_has_no_label():
    assert is_late(None, estimated) is None
