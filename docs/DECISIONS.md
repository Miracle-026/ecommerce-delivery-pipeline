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

## Differences from the PRD's figures

| Check | PRD | Official files | Cause |
|---|---|---|---|
| Repeated review_id | 827 | 814 | Official file has 99,224 reviews; the PRD's copy had 100,000 |
| 1-2 stars, late / on time | 63% / 10% | 62% / 9% | Same |
| Routes | 409 | 410 | Seller of the most expensive item, not the first listed |
| All orders on the top 20% of routes | 94% | 95% | Same |

All other figures match. No conclusion changes.
