"""Invented orders for the model tests. Long routes are usually the late ones."""

import numpy as np
import pandas as pd

from delay_ews.model.data import EXPERIMENTAL, NUMBERS


def make_orders(count: int = 3000, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    orders = pd.DataFrame(
        {name: rng.integers(1, 30, count).astype(float) for name in NUMBERS + EXPERIMENTAL}
    )
    orders["order_id"] = [f"o{number}" for number in range(count)]
    orders["distance_km"] = rng.uniform(0, 3000, count)
    orders.loc[::50, "distance_km"] = np.nan  # some postcodes have no known point
    orders["same_state"] = rng.integers(0, 2, count).astype(float)
    orders["seller_prior_late_rate"] = rng.uniform(0, 0.2, count)
    orders["customer_state"] = rng.choice(["SP", "RJ", "BA"], count)
    orders["seller_state"] = rng.choice(["SP", "PR"], count)
    orders["product_category"] = rng.choice(["toys", "perfumery"], count)

    risk = np.where(orders["distance_km"] > 2000, 0.4, 0.05)
    orders["is_late"] = (rng.random(count) < risk).astype(int)
    days = np.sort(rng.uniform(0, 515, count))  # January 2017 to the end of May 2018
    orders["purchased_at"] = pd.Timestamp("2017-01-01") + pd.to_timedelta(days, unit="D")
    # An order that is on time takes 10 days, a late one 24.
    wait = np.where(orders["is_late"] == 1, 24, 10)
    orders["delivered_at"] = orders["purchased_at"] + pd.to_timedelta(wait, unit="D")
    return orders
