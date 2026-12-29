# How leakage is prevented

Leakage means the model is trained on something it could not have known when it had to
decide. Scores then look good in testing and fall apart in real use. Here the decision is
made at purchase, so every input must have been known at that moment.

## How a simple seller late rate leaks

The obvious query is "late orders divided by all orders, per seller". It leaks twice:

1. It includes orders that finished **after** this purchase.
2. It includes **this order's own outcome**, which is the answer itself.

Keeping only orders *bought* earlier is still wrong. An order bought yesterday has no outcome
yet. What matters is when the outcome became **known**.

## When an outcome becomes known

`fct_orders.outcome_known_at` holds this time.

| What happened | Known from |
| --- | --- |
| Delivered by the estimated date | The moment of delivery |
| Not delivered by the estimated date | The start of the next day, even if it arrives later |
| Canceled or unavailable | Never, so it does not count |
| Marked delivered, but with no date | Never, so it does not count |

## A worked example

An order is bought from seller A on 10 March at 12:00. Seller A's other orders:

| Order | Estimated | Delivered | Counts? |
| --- | --- | --- | --- |
| a | 8 March | 5 March | Yes, on time |
| b | 6 March | 12 March | Yes, late. Known since 7 March |
| c | 15 March | 10 March, 15:00 | No, it arrives three hours after the purchase |
| d | 20 March | 25 March | No, nobody knows yet that it will be late |

So `seller_prior_orders` is 2, and one of them was late. The simple query would say 2 late
out of 4. If a third of the platform's known orders were late, the smoothed rate is
(1 + 20 × 1/3) / (2 + 20) = 0.35. `tests/test_features.py` checks this same example.

## What protects each layer

- **Raw:** the replay hides every event after the simulated date.
- **Features:** `ml_features` has no label, delivery time, review or status column.
- **Training (Phase 3):** a row is used only if `outcome_known_at` is before the cut-off.

## How it is tested

1. **Rebuild test** (`dbt/tests/seller_history_has_no_leakage.sql`, in every `dbt build`).
   For 100 sample orders it hides everything after the purchase, counts the history again in
   a plain way, and compares.
2. **Future test** (`tests/test_features.py`, in CI). It builds the features on 31 March and
   again after three more months of data. No existing row may change.

To check that the rebuild test can fail, the history logic was broken in four ways on the
real data. It caught all four:

| Mistake made on purpose | Sample orders that failed |
| --- | --- |
| Count past orders from their purchase | 100 of 100 |
| Count a late order only once it is delivered | 98 of 100 |
| Count the whole timeline, future included | 100 of 100 |
| Treat orders that never arrived as on time | 100 of 100 |

## Known limits

- Product details and postcode points are loaded once, because the files do not say when
  they changed.
- Five orders from 2016 were delivered and later canceled. They are never counted, though
  they looked delivered for a while. This cannot affect orders bought from 2017 on, which is
  where training starts.
