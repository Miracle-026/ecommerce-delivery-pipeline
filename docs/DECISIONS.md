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
- **No dbt packages.** The one extra test we need, a key made of two columns, is six lines.
- **Two category names were translated by hand**, because Olist's list leaves them out.
- **A product weight of 0 g is treated as missing.** Four products have it.

## Differences from the PRD's figures

| Check | PRD | Official files | Cause |
|---|---|---|---|
| Repeated review_id | 827 | 814 | Official file has 99,224 reviews; the PRD's copy had 100,000 |
| 1-2 stars, late / on time | 63% / 10% | 62% / 9% | Same |
| Routes | 409 | 410 | Seller of the most expensive item, not the first listed |
| All orders on the top 20% of routes | 94% | 95% | Same |

All other figures match. No conclusion changes.
