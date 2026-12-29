# Decisions

## Tools
- **Postgres 18 everywhere.** Laptop, CI and Neon match, so local results carry over.
- **No Kaggle token.** The dataset is public, so anyone can run the project without an account.
- **Schemas created in Phase 0, not Phase 1.** Database permissions attach to schemas.
- **Squash merges and a protected main.** One commit per issue, and CI must pass first.

## Data
- **Dataset pinned to version 2**, the latest. License: CC BY-NC-SA 4.0.
- **Late means the delivery date is after the estimated date.** Comparing timestamps
  would wrongly mark 1,292 same-day deliveries as late (8.1% instead of 6.8%).

## Ingestion and replay
- **Every run rebuilds the full picture for its date, then writes only the differences.**
  It takes about 4 seconds, and a run repairs any gap left by an earlier one. Loading only
  "today's events" would be faster but would miss them for good if a run were skipped.
- **The clock is the latest successful run in `ops.pipeline_runs`.** A failed day is
  retried by the next run. A date before the clock changes nothing.
- **No foreign keys in `raw`.** One orphan row would otherwise block a whole load. The cost
  is that Postgres will not catch orphans, so dbt relationship tests must.
- **A late order never says "delivered" early.** When the estimated date passes, only orders
  that ended another way, or have no delivery date, take the file's final status.
- **Reviews appear when answered**, not when the survey is sent. The score does not exist
  before that.
- **Sellers, products and postcodes are loaded once, in full.** The files do not say when
  they first appeared. Features must therefore not use a seller's mere presence.
- **One run at a time**, using a Postgres advisory lock as well as the workflow's
  `concurrency` group, because the group does not cover a run started from a laptop.
- **The lock needs Neon's direct address**, not the one with `-pooler` in its name. A pooler
  can switch connections mid-run and lose the lock.
- **Postcodes keep 19,010 of 19,015 prefixes.** Five have no point inside Brazil.
- **The schedule is off until the variable `REPLAY_ENABLED` is `true`**, so merging the
  workflow does not start writing to Neon.

## Warehouse
- **dbt gets its connection from `DATABASE_URL`**, through `delay_ews.warehouse`. Python and
  dbt then always use the same database.
- **Staging models are views, one per raw table.** They only rename and clean, so they
  take no space on Neon and are never out of date.
- **Marts are tables, rebuilt in full each run.** All 99,441 orders take about 10 seconds,
  tests included. Updating only new rows would be faster at a larger scale, but harder to
  keep right.
- **`fct_orders` has one row per order, including the 775 with no items.** They are real
  orders, so the dashboard counts them. The model does not score them.
- **For an order with several sellers, the most expensive item decides the seller**, product
  and category. On a tie, the lowest item number wins.
- **`dim_customers` has one row per `customer_id`, so one per order.** People move, and the
  distance needs the address that order used.
- **`is_late` is filled for 96,476 orders, not the PRD's 96,470.** The other six were
  delivered and then canceled. Their `outcome_known_at` is empty, so training skips them.
- **Impossible event times give a warning, not a failure.** They are errors in the source
  (166 orders and 23 orders) that we cannot fix.
- **`make freshness` warns 26 hours after the last successful run and fails after 50.** That
  is one missed daily run, then two. The daily job does not run it, because it would check
  itself just after succeeding. The app will show the last run in Phase 4.
- **The daily job runs dbt after the replay, in its own step.** If dbt fails, the new raw
  rows stay saved and the next run builds from them.
- **No dbt packages.** The one extra test we need, a key made of two columns, is six lines.
- **Two category names were translated by hand**, because Olist's list leaves them out.
- **A product weight of 0 g is treated as missing.** Four products have it.

## Model features
- **Seller history is a running total over a timeline of purchases and outcomes.** An order
  sees only outcomes that became known before it was bought. Comparing every order with
  every earlier order gives the same answer, but far more slowly.
- **An order that never arrived counts as late in its seller's history**, from the day after
  its estimated date. It has no label, so the model does not train on it.
- **An order counts only towards the history of its main seller.**
- **A distance is empty when a postcode has no known point** (490 orders). The model must
  treat it as unknown, not as 0 km.
- **72 orders have no seller late rate.** They were bought by 4 October 2016, before any
  outcome was known, and training starts in 2017.
- **Five orders from 2016 are a known exception.** They were delivered, then canceled weeks
  later. We never count them, although a person at the time would have, briefly. This cannot
  affect orders bought from 2017 on.
- **The three experimental features are left to Phase 3** (`platform_late_14d`,
  `state_late_30d`, `seller_open_orders`), because the backtests decide whether to keep them.

## Differences from the PRD's figures

| Check | PRD | Official files | Cause |
|---|---|---|---|
| Repeated review_id | 827 | 814 | Official file has 99,224 reviews; the PRD's copy had 100,000 |
| 1-2 stars, late / on time | 63% / 10% | 62% / 9% | Same |
| Routes | 409 | 410 | Seller of the most expensive item, not the first listed |
| All orders on the top 20% of routes | 94% | 95% | Same |

All other figures match. No conclusion changes.
