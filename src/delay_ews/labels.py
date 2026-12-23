from datetime import datetime


def is_late(delivered_at: datetime | None, estimated_at: datetime) -> bool | None:
    """Return True if an order arrived after its estimated delivery date.

    Compares calendar dates only. Olist stores every estimated date as midnight,
    so comparing full timestamps would mark same-day deliveries as late.
    Undelivered orders return None: they have no label yet.
    """
    if delivered_at is None:
        return None
    return delivered_at.date() >= estimated_at.date()
