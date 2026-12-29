"""The four time periods from the PRD, and which orders each one may use."""

from dataclasses import dataclass

import pandas as pd

TRAINING_START = pd.Timestamp("2017-01-01")  # 2016 has too few orders


@dataclass(frozen=True)
class Period:
    """Train on orders delivered before the cut-off, then score orders bought from it on."""

    name: str
    cutoff: pd.Timestamp
    end: pd.Timestamp  # the first moment after the last scored order

    def training_rows(self, orders: pd.DataFrame) -> pd.DataFrame:
        """Orders that already had a label at the cut-off, as a real run that day would see.

        Filtering on the purchase date would leak: an order bought on 31 October has no
        label on 1 November. An overdue order that has not arrived is left out too. Its
        label needs a delivery, and nobody knew yet whether it would ever arrive.
        """
        old_enough = orders["purchased_at"] >= TRAINING_START
        return orders[old_enough & (orders["delivered_at"] < self.cutoff)]

    def split_for_calibration(self, orders: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
        """Split the training rows: older ones to fit, the last two months to calibrate."""
        train = self.training_rows(orders)
        recent = train["delivered_at"] >= self.cutoff - pd.DateOffset(months=2)
        return train[~recent], train[recent]

    def scoring_rows(self, orders: pd.DataFrame) -> pd.DataFrame:
        bought = orders["purchased_at"]
        return orders[(bought >= self.cutoff) & (bought < self.end)]


def _period(name: str, cutoff: str, end: str) -> Period:
    return Period(name, pd.Timestamp(cutoff), pd.Timestamp(end))


BACKTESTS = [
    _period("Nov-Dec 2017", "2017-11-01", "2018-01-01"),
    _period("Jan-Mar 2018", "2018-01-01", "2018-04-01"),
    _period("Apr-May 2018", "2018-04-01", "2018-06-01"),
]

# Used once, after every choice is fixed. Nothing else may score these orders.
FINAL_TEST = _period("Jun-Aug 2018", "2018-06-01", "2018-09-01")
