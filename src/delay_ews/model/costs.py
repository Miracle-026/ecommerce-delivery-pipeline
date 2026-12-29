"""When is acting on a risky order worth its cost?

Every cost here is an ASSUMPTION. Olist publishes no such figures.
"""

from dataclasses import dataclass

import numpy as np

LATE_COSTS = [10, 25, 50]


@dataclass(frozen=True)
class Action:
    """Something to do for an order before it is sent."""

    name: str
    cost: float
    effectiveness: float  # the share of the late cost it avoids, on average

    def break_even(self, late_cost: float) -> float:
        """The lateness probability above which acting is expected to pay.

        Acting saves probability x effectiveness x late cost, and always costs its price.
        A result above 1 means it can never pay.
        """
        return self.cost / (self.effectiveness * late_cost)

    def net_value(self, is_late: np.ndarray, flagged: np.ndarray, late_cost: float) -> float:
        """What acting on the flagged orders would have saved, minus what it cost."""
        return self.value(np.sum(np.asarray(is_late)[flagged]), np.sum(flagged), late_cost)

    def value(self, caught: int, flagged: int, late_cost: float) -> float:
        """The same, from two counts: late orders among the flagged, and all flagged orders."""
        return self.effectiveness * late_cost * caught - self.cost * flagged


MESSAGE = Action("message the customer early", cost=0.5, effectiveness=0.15)
ACTIONS = [
    MESSAGE,
    Action("upgrade shipping, works 25%", cost=6, effectiveness=0.25),
    Action("upgrade shipping, works 50%", cost=6, effectiveness=0.50),
    Action("upgrade shipping, works 100%", cost=6, effectiveness=1.00),
]

# An order is flagged when the cheapest action is expected to pay: 0.5 / (0.15 x 25) = 13.3%.
FLAG_THRESHOLD = MESSAGE.break_even(late_cost=25)
