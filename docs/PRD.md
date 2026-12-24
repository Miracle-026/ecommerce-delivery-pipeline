# Delivery Delay Early-Warning System: PRD and Roadmap

8 Dec 2026 · @Chukwuanugo Onuchukwu

## Summary

This project scores each new order for late-delivery risk at the moment of purchase, using Brazilian marketplace data from Olist (2016–2018). It ranks orders so an operations team can act on the riskiest few, and shows where delays come from.

The claim to prove is not that the model saves money. A first test shows it ranks risk usefully but rarely justifies an expensive shipping upgrade, so the project must show honestly when acting pays.

| Release | Contains | Skills it shows |
| --- | --- | --- |
| v1.0, about week 10 | Replayed daily pipeline, dbt warehouse, risk model, dashboard, monitoring | Data engineering, analysis, data science, ML engineering |
| v2.0, about week 13 | LLM classification of customer reviews, measured against hand labels | Annotation, AI engineering |

| Decision | Choice | Reason |
| --- | --- | --- |
| Database | Neon free Postgres | 1 GB per project and wakes itself after idling; Supabase's free tier gives 500 MB and pauses after a quiet week |
| Transformation | dbt Core 1.x with dbt-postgres | Tests and lineage built in; Postgres support in dbt 2.0 is still missing or experimental |
| Orchestration | GitHub Actions | Free for public repositories; one daily job does not need Airflow |
| Model | XGBoost against logistic regression and simpler baselines | The simpler model won one of three test periods on PR-AUC |
| Prediction moment | At purchase | Action has to happen before dispatch |
| Class imbalance | No resampling by default; calibrate, then set the threshold from costs | Resampling and class weights distort probabilities |
| Python | 3.12 with uv | Streamlit Community Cloud reads `uv.lock` first |

## What the data shows

Late deliveries are 6.8% of delivered orders, and the monthly rate swings from about 1% to 19%. A single train and test split would therefore give a misleading answer.

*Chart: The monthly late rate swings from 1% to 19% (Public copy of the Olist files, Jan 2017 to Aug 2018; shaded periods are used for evaluation)*

+ Delivered orders arriving after the promised date, by purchase month
+ Backtest 1 · Backtest 2 \[Jan 2018 – Mar 2018\] · Backtest 3 \[Apr 2018 – May 2018\] · Final test \[Jun 2018 – Aug 2018\]
+ 6.8% overall
+ Jan 2017: 2.9% late (22 of 750)
+ Feb 2017: 3.0% late (49 of 1653)
+ Mar 2017: 4.6% late (116 of 2546)
+ Apr 2017: 6.6% late (151 of 2303)
+ May 2017: 3.0% late (106 of 3545)
+ Jun 2017: 3.0% late (95 of 3135)
+ Jul 2017: 2.8% late (108 of 3872)
+ Aug 2017: 2.9% late (122 of 4193)
+ Sep 2017: 4.4% late (182 of 4150)
+ Oct 2017: 4.2% late (187 of 4478)
+ Nov 2017: 12.4% late (904 of 7288) (Backtest 1)
+ Dec 2017: 7.5% late (411 of 5513) (Backtest 1)
+ Jan 2018: 5.7% late (403 of 7069) (Backtest 2)
+ Feb 2018: 14.1% late (926 of 6555) (Backtest 2)
+ Mar 2018: 19.0% late (1328 of 7003) (Backtest 2)
+ Apr 2018: 4.5% late (306 of 6798) (Backtest 3)
+ May 2018: 6.6% late (443 of 6749) (Backtest 3)
+ Jun 2018: 1.2% late (71 of 6096) (Final test)
+ Jul 2018: 3.4% late (208 of 6156) (Final test)
+ Aug 2018: 6.2% late (393 of 6351) (Final test)

Checked on 8 December 2026 against a [public copy of the Kaggle files](https://github.com/dujiaying/olist). Re-run these checks on the [official download](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) in Phase 0, because the copy may be an older version.

| Finding | What to do |
| --- | --- |
| Every estimated delivery date is stored as midnight, so comparing timestamps marks 1,292 same-day deliveries late (8.1% instead of 6.8%) | Compare calendar dates |
| The 20% of state-to-state routes with the most late orders hold 96% of late orders, but also 94% of all orders (409 routes) | Rank routes by late orders above what their volume predicts |
| 63% of late orders get 1 or 2 stars, against 10% of on-time orders | Use this as the evidence that lateness matters |
| 99,441 orders, of which 96,470 are delivered and have a delivery date | Train on delivered orders only |
| 1,278 orders (1.3%) involve more than one seller | Apply one fixed rule to combine sellers |
| 775 orders have no items | Do not score them; test that they stay excluded |
| 1,000,163 location rows cover 19,015 postcode prefixes; 42 points fall outside Brazil | Clean and aggregate before upload |
| 278 customers and 7 sellers have no location match | Allow a missing distance |
| `review_id` repeats 827 times | Key reviews on `review_id` and `order_id` together |
| 166 orders show carrier pickup before purchase and 23 show delivery before pickup | Raise data-quality warnings |
| The median promised window is 23 days; the median actual delivery is 10 | Expect the promised window to be a strong feature |

### Feasibility test

An untuned XGBoost model ranks risk better than chance but is far from strong. All three periods fall before June 2018, so no model has been run on the final test period.

| Orders scored | Late rate | ROC-AUC | PR-AUC | Late share in riskiest 10% | Best net value per 1,000 orders if upgrades work 100% / 50% of the time |
| --- | --- | --- | --- | --- | --- |
| Nov–Dec 2017 | 10.3% | 0.59 | 0.14 | 16.5% | 8 / 1 |
| Jan–Mar 2018 | 12.9% | 0.69 | 0.25 | 30.2% | 199 / 3 |
| Apr–May 2018 | 5.5% | 0.75 | 0.16 | 18.9% | 17 / 0 |

- Net value assumes a late order costs 25 units and an upgrade costs 6. The threshold was chosen with hindsight, so real results would be lower.
- Logistic regression, on a smaller feature set with recent late rates, beat XGBoost in the first period (PR-AUC 0.18, ROC-AUC 0.67).
- The riskiest 10% of orders caught only 16–34% of late ones.
- Adding recent late-rate features to XGBoost helped slightly in one period and hurt in two.

## Goals, users and scope

Operations currently learns about a late delivery after it happens. There is no risk signal at purchase and no reliable view of which routes and sellers cause delays.

| ID | Goal | Measure | Pass mark |
| --- | --- | --- | --- |
| G1 | Rank orders by risk | Late rate in the riskiest 10% divided by the overall rate, averaged over backtests | At least 2.0 |
| G2 | Beat simple baselines | PR-AUC against seller late rate alone and logistic regression | Higher in 2 of 3 periods, otherwise ship the simpler model |
| G3 | Show when acting pays | Break-even analysis across action cost and effectiveness | Published, including the losing cases |
| G4 | Locate bottlenecks | Late orders above expected, by route and seller | Shown with order counts |
| G5 | Rerunnable pipeline | Table contents after running the same day twice | Identical |
| G6 | Reproducible | Fresh clone to running app on a local database | 10 minutes or less |
| G7 | Tested | CI on every pull request and push to `main` | `main` stays green |
| G8 | Honest and explainable | PR-AUC, ROC-AUC, calibration, threshold reasoning, SHAP | All in `EVALUATION.md` |

A positive saving is deliberately not a goal. Requiring one would push the work towards flattering assumptions.

| User | Needs |
| --- | --- |
| Operations analyst (simulated) | Daily on-time rate, worst routes and sellers |
| Operations manager (simulated) | The riskiest new orders and whether acting is worth it |
| Hiring reviewer (real) | Evidence of judgement within about 90 seconds, without running code |

**In scope:** daily replayed ingestion, dbt warehouse, leakage-safe features, late-delivery classifier, explanations, Streamlit app, prediction monitoring, CI, documentation, and review classification in v2.0.

**Out of scope:** streaming, automated retraining, app logins, information from after purchase as model input, and any claim of real financial savings.

## Architecture and stack

A scheduled job reveals one day of history at a time, and everything downstream reads from Postgres.

*Diagram: Everything downstream reads from Postgres (System components and data flow)*

+ Kaggle files · Olist CSVs, not committed
+ Daily replay · GitHub Actions and Python
+ Raw tables and run log · raw and ops schemas
+ Marts in Neon Postgres, built by dbt (highlighted) · facts, dimensions, model features, risk predictions
+ Training · By hand, tracked in MLflow
+ Daily scoring · Same job, after dbt
+ Streamlit app · Read-only database role
+ CI runs the same code against a temporary Postgres with invented rows.
+ Kaggle files → Daily replay
+ Daily replay → Raw tables and run log
+ Raw tables and run log → Marts in Neon Postgres, built by dbt: dbt
+ Marts in Neon Postgres, built by dbt → Training: past orders
+ Marts in Neon Postgres, built by dbt ↔ Daily scoring: features in, scores out
+ Marts in Neon Postgres, built by dbt → Streamlit app: reads
+ Training → Daily scoring: saved model

| Layer | Tools | Note |
| --- | --- | --- |
| Language and quality | Python 3.12, uv, ruff, pytest | Keep one dependency file, `uv.lock` |
| Database | Neon Postgres; Docker Postgres locally and in CI | Free plan: [1 GB storage and 100 compute-hours a month](https://neon.com/faqs/free-plan-limits-and-quotas) |
| Ingestion | Python, psycopg 3, kagglehub | Kaggle token held as a secret |
| Transformation | dbt Core 1.x, dbt-postgres | Pin `dbt-core<2.0` |
| Orchestration | GitHub Actions | Run at 08:17 UTC, away from the busy top of the hour |
| Modelling | scikit-learn, XGBoost, SHAP, MLflow (local) | Pin versions so the saved model loads |
| App | Streamlit, Plotly, Community Cloud | Connects with a read-only database role |
| AI layer (v2.0) | LLM API behind one interface (Gemini free tier first), Label Studio, Argos Translate | Free-tier limits are shown per project in the provider's console |

```text
ecommerce-delivery-pipeline/
├── .github/workflows/   ci.yml, daily_replay.yml
├── data/                downloads, git-ignored
├── src/delay_ews/
│   ├── config.py
│   ├── db.py
│   ├── ingest/          download.py, replay.py, load.py
│   ├── model/           split.py, train.py, evaluate.py, score.py
│   └── reviews/         translate.py, classify.py, evaluate.py (v2.0)
├── dbt/                 models/staging, models/marts, tests, seeds
├── sql/                 001_schemas.sql, 002_roles.sql
├── app/                 streamlit_app.py
├── tests/               unit, integration, fixtures (invented rows only)
├── models/              saved pipeline, model_card.md
├── docs/                PRD.md, ARCHITECTURE.md, DECISIONS.md, JOURNAL.md
├── .env.example
├── docker-compose.yml
├── Dockerfile
├── Makefile             load, replay, features, train, score, app, test
├── pyproject.toml
├── uv.lock
├── EVALUATION.md
└── README.md
```

On Windows, work inside WSL so that `make` and Docker behave as they do in CI.

## Data design

The database only ever holds what would have been known on the simulated date.

### Daily replay

1. The first load contains everything known at the end of 31 May 2018.
2. Each run moves the simulated clock forward one day. `--as-of` and `--days` override this for tests and backfills.
3. New orders arrive as placed. Approval, pickup, delivery and reviews appear when their own dates are reached.
4. Status comes from the timestamps revealed so far. Cancelled, unavailable and stuck orders take their final status once the estimated date passes.
5. Writes use `ON CONFLICT DO UPDATE`, only when something changed. A filled value never becomes empty again.
6. Running the same date twice leaves the tables identical.
7. When the history runs out, the run records zero rows and succeeds.

### Tables

| Table | One row per | Notes |
| --- | --- | --- |
| `raw.orders` | `order_id` | Updated as events arrive |
| `raw.order_items` | `order_id`, `order_item_id` | Arrives with its order |
| `raw.customers` | `customer_id` | One per order; use `customer_unique_id` for repeat buyers |
| `raw.sellers`, `raw.products` | seller, product | Loaded once |
| `raw.geolocation` | postcode prefix (stored as text) | Median coordinates, points outside Brazil removed |
| `raw.order_reviews` | `review_id`, `order_id` | Not used by the delay model |
| `ops.pipeline_runs` | run | As-of date, rows inserted, updated and unchanged, status, times, error |
| `marts.fct_orders` | order | Includes `is_late` |
| `marts.dim_customers`, `dim_sellers`, `dim_products`, `dim_dates` | entity | Category names translated through a dbt seed |
| `marts.ml_features` | order with items | Model inputs only |
| `marts.order_risk_predictions` | order, model version | Probability, flag, scored time |

### Late label

`is_late` is true when the delivery date is after the estimated date, comparing dates only. It is empty for undelivered orders, and the model card states that these are excluded from training.

### Leakage rules

1. The prediction time is `order_purchase_timestamp`. A feature may use only what existed then.
2. An earlier order counts towards history only once its outcome is known: at delivery if on time, or the day after the estimated date if still undelivered. Cancelled and unavailable orders never count.
3. A training row is usable only if its outcome was known before the training cut-off.
4. The current order's approval, pickup and delivery times, reviews and final status are never inputs.
5. A test rebuilds history features for sample orders from only the rows known at purchase, and compares.

### Features

| Feature | Definition |
| --- | --- |
| `promised_days` | Estimated date minus purchase date |
| `distance_km` | Haversine distance from seller to customer postcode centre; the longest if several sellers |
| `customer_state`, `seller_state`, `same_state` | Seller of the highest-priced item |
| `item_count`, `seller_count` | Counts within the order |
| `total_price`, `total_freight`, `freight_ratio` | Sums, and freight divided by price |
| `total_weight_g`, `total_volume_cm3` | Sums over items |
| `product_category` | Category of the highest-priced item, or `unknown` |
| `purchase_weekday`, `purchase_hour` | From the purchase time |
| `seller_prior_orders` | Seller's orders with a known outcome before this purchase |
| `seller_prior_late_rate` | (late + 20 × platform rate) / (orders + 20), both as of purchase |
| Experiments: `platform_late_14d`, `state_late_30d`, `seller_open_orders` | Keep only if they help across backtest periods |

Purchase month is left out: with under two years of data, the model would memorise particular months.

## Requirements

Every GitHub issue should name the requirement it delivers.

### A. Ingestion

- **A1** Download the dataset with kagglehub. Never commit data files.
- **A2** Load the `raw` tables with the keys listed under Data design.
- **A3** Replay by as-of date, following the replay rules.
- **A4** Rerunning a date changes no row.
- **A5** Record every run. A failed run is marked failed and leaves no partial data.
- **A6** Run daily from GitHub Actions, with a `concurrency` group and a manual trigger.

### B. Warehouse

- **B1** Build staging and mart models in dbt, each with a stated grain.
- **B2** Compute `is_late` as defined under Late label.
- **B3** Build `ml_features` under the leakage rules.
- **B4** Test unique and non-null keys, allowed statuses, relationships, timestamp order, and feature row counts against `fct_orders`.
- **B5** Check that the last successful run is recent.

### C. Model

- **C1** Build baselines first: overall rate, seller late rate, logistic regression.
- **C2** Train XGBoost without resampling; try class weights as an experiment.
- **C3** Evaluate with the time periods under Model and evaluation.
- **C4** Report PR-AUC, ROC-AUC, precision, recall, lift in the riskiest 10% and a calibration curve. Never accuracy alone.
- **C5** Produce overall and per-order SHAP explanations.
- **C6** Save preprocessing and model as one `joblib` pipeline with `model_card.md`.
- **C7** Score new orders each day.
- **C8** As outcomes arrive, compare predicted and actual late rates and top-10% lift by week.

### D. App

- **D1** Overview: on-time rate by state, weekly trend, route and seller bottlenecks.
- **D2** Risk: new orders ranked by risk, per-order explanation, a what-if form.
- **D3** Costs: sliders for late cost, action cost and effectiveness, showing flagged volume, recall and net value.
- **D4** Monitoring: run history and predicted against actual.
- **D5** Cache the model and queries, and show a clear message if the database is unreachable.

### E. Documentation

- **E1** The README opens with the problem, the result in numbers, the live link and screenshots.
- **E2** A copy-and-paste section runs the project locally in 10 minutes.
- **E3** `EVALUATION.md` covers baselines, backtests, calibration, break-even and limits.
- **E4** `docs/ARCHITECTURE.md` has a diagram and at least three trade-offs.
- **E5** Credit Olist and its licence, [reported as CC BY-NC-SA 4.0](https://scripts-and-tables.github.io/daa/data/) (non-commercial). Confirm it on Kaggle.

### F. AI layer (v2.0)

- **F1** Write labelling guidelines before labelling: late or not received, damaged or faulty, wrong or missing item, not as described, service problem, praise, other.
- **F2** Hand-label 300–500 reviews. Relabel 50 a week later and report your own agreement.
- **F3** Keep a locked test set that is never used to write prompts.
- **F4** Compare a simple text classifier with the LLM.
- **F5** Require structured output, validate it, version prompts, cache responses and record tokens.
- **F6** Report macro-F1, per-class precision and recall, and typical errors.
- **F7** Add complaint types by route and seller to the app.

Reviews are in Portuguese. If you cannot read it, label with a machine translation beside the original, use a different tool from the classifier, and state this limit.

### Non-functional

- No recurring cost.
- Secrets live only in `.env` (git-ignored) and in GitHub and Streamlit secrets.
- Use separate database roles: read and write for the pipeline, read-only for the app.
- CI uses a temporary Postgres with invented rows, never the live database.
- Logs are structured, and a daily run finishes within 10 minutes.
- Send only this public, anonymised data to a free LLM tier, since providers may use free-tier prompts for training.

## Model and evaluation

All choices are made on three backtests, and the final test period is scored once.

| Period | Training uses outcomes known before | Orders scored |
| --- | --- | --- |
| Backtest 1 | 1 November 2017 | Nov–Dec 2017 |
| Backtest 2 | 1 January 2018 | Jan–Mar 2018 |
| Backtest 3 | 1 April 2018 | Apr–May 2018 |
| Final test | 1 June 2018 | Jun–Aug 2018 |

- Training data starts in January 2017, because 2016 is too sparse.
- In each period, fit on older data and calibrate on the two months just before the cut-off.
- The final test period has a lower late rate (3.6%) than the history before it, so expect weaker precision.
- The live database only reveals history up to the simulated date. For the final test, load a local database with `--as-of 2018-10-31`.
- The replay covers the same months. Make no modelling choice from what the app shows after June 2018.

### Cost model

Flag an order when the expected benefit of acting exceeds the cost, using calibrated probability p, effectiveness e, late cost C(late) and action cost C(action).

```latex
\text{flag if } p > \frac{C_{action}}{e \times C_{late}} \qquad \text{net value} = e \times C_{late} \times TP - C_{action} \times (TP + FP)
```

TP is flagged orders that would have been late, and FP is flagged orders that would not.

| Action (invented figures, late cost 25) | Action cost | Assumed effectiveness | Probability needed to break even |
| --- | --- | --- | --- |
| Upgrade shipping, always works | 6 | 100% | 24% |
| Upgrade shipping | 6 | 50% | 48% |
| Message the customer early | 0.5 | 15% of the late cost avoided | 13% |

Only the cheap message clears its bar in all three backtests, where the riskiest 10% of orders were 16–30% late. Even it may not pay in a quiet period. Show late cost at 10, 25 and 50 and effectiveness at 25%, 50% and 100%, and say plainly that every figure is an assumption.

## Roadmap

Version 1.0 takes about 10 weeks at 12 hours a week, and version 2.0 about 3 more. Do not start a phase until the one before meets its exit gate, and start applying for jobs once v1.0 is live.

*Chart: Version 1.0 is ready at week 10 and the AI layer follows (Planned phases by week, assuming about 12 hours a week)*

+ v1.0: start applying \[≈ W10/W11\] · v2.0
+ W1 · W2 · W3 · W4 · W5 · W6 · W7 · W8 · W9 · W10 · W11 · W12 · W13
+ 0\. Foundation · Gate: CI passes · Week 1
+ 1\. Replay pipeline · Gate: reruns change nothing · Weeks 2 to 3
+ 2\. Warehouse · Gate: leakage test passes · Weeks 4 to 5
+ 3\. Model · Gate: final test run once · Weeks 6 to 7
+ 4\. App and monitoring · Gate: live link works · Weeks 8 to 9
+ 5\. Release v1.0 · Gate: a stranger can run it · Week 10
+ 6\. AI layer · Gate: LLM scores published · Weeks 11 to 13

### Phase 0: Foundation (week 1, about 12 hours)

**Learn:** Git branches and pull requests, virtual environments, environment variables, basic Docker.

- [ ] Repository layout, `pyproject.toml`, uv, ruff, pytest
- [ ] `docker-compose.yml` with Postgres, and `.env.example`
- [ ] Neon project with pipeline and app roles
- [ ] Kaggle token and download script
- [ ] CI workflow running lint and tests
- [ ] A notebook that repeats the data checks above
- [ ] Export this document to `docs/PRD.md`; create milestones and issues

**Exit gate:** CI passes on a pull request, a fresh clone connects to local Postgres, and your data checks match or differences are written down.

**Be ready to answer:** Why must a secret never enter Git history? What does a lock file protect you from?

### Phase 1: Ingestion and replay (weeks 2–3, about 20 hours)

**Learn:** table design, keys, transactions, upserts, logging, GitHub Actions.

- [ ] Schemas for `raw` and `ops` (A2)
- [ ] Download and first load as of 31 May 2018 (A1, A2)
- [ ] Replay by date with upserts (A3, A4)
- [ ] Run log and rollback on failure (A5)
- [ ] Tests: same date twice, earlier date after later, forced failure
- [ ] Scheduled workflow (A6)

**Exit gate:** a repeated date changes nothing, a forced failure leaves no partial data, and two scheduled runs have succeeded.

**Be ready to answer:** What makes a pipeline idempotent? What happens if two runs overlap?

### Phase 2: Warehouse and features (weeks 4–5, about 22 hours)

**Learn:** dimensional modelling, grain, joins, window functions, dbt.

- [ ] Staging models, fact and dimension tables (B1, B2)
- [ ] Distance and seller history features (B3)
- [ ] dbt tests and the leakage test (B4, B5)
- [ ] A short note on how leakage was prevented

**Exit gate:** `dbt build` passes, row counts reconcile, and you can work out one order's seller history by hand.

**Be ready to answer:** What is the grain of `fct_orders`? How does a naive seller late rate leak the future?

### Phase 3: Model (weeks 6–7, about 28 hours)

**Learn:** precision and recall, PR-AUC against ROC-AUC, calibration, time-based validation, SHAP, experiment tracking.

- [ ] Time-split module and baselines (C1, C3)
- [ ] XGBoost experiments tracked in MLflow (C2)
- [ ] Calibration, break-even and threshold (C4)
- [ ] SHAP, saved pipeline and model card (C5, C6)
- [ ] On a fully loaded local database, run the final test once and write `EVALUATION.md`

**Exit gate:** G1 to G3 are reported, passed or failed, and the final test has been run once.

**Be ready to answer:** Why not accuracy? Why not resampling? Why did performance differ between periods?

### Phase 4: App, scoring and monitoring (weeks 8–9, about 20 hours)

**Learn:** Streamlit, chart design, caching, access control, model monitoring.

- [ ] Daily scoring step and monitoring tables (C7, C8)
- [ ] Overview, risk, cost and monitoring pages (D1–D4)
- [ ] Caching and error states (D5)
- [ ] Deploy to Community Cloud

**Exit gate:** the live link works in a private window, a week of scored orders is visible, and a database outage shows a clear message.

**Be ready to answer:** How would you know the model had got worse? Why is the app's database role read-only?

### Phase 5: Release v1.0 (week 10, about 12 hours)

**Learn:** technical writing, explaining trade-offs.

- [ ] README, architecture document, screenshots or a short recording (E1–E5)
- [ ] `Dockerfile` and a fresh-clone run
- [ ] Tag v1.0, add CV bullets with your measured numbers, write a short post

**Exit gate:** someone else follows the README without asking you anything.

**Be ready to answer:** Explain the project in 60 seconds. What would change at 100 times the data?

### Phase 6: AI layer, v2.0 (weeks 11–13, about 30 hours)

**Learn:** annotation guidelines, label agreement, LLM APIs, structured output, evals.

- [ ] Guidelines and labelled sets (F1–F3)
- [ ] Baseline and LLM classifier (F4, F5)
- [ ] Evaluation harness and a CI check on cached outputs (F6)
- [ ] Complaint view in the app and tag v2.0 (F7)

**Exit gate:** baseline and LLM scores on the locked set are published, with cost per 1,000 reviews.

**Be ready to answer:** How do you know the LLM is good enough? What did you do with ambiguous reviews?

### Phase 7: Optional stretch

Only after v2.0: move scheduling to Airflow, serve scores through a FastAPI service on AWS or Azure, or define the infrastructure with Terraform. Pick the one that appears most in the job adverts you are applying to.

## Risks and ways of working

The two biggest risks are leaking future information and being tempted to dress up a weak result.

| Risk | Response |
| --- | --- |
| Leakage inflates results | Leakage rules and test |
| The model does not beat the baselines | Ship the simpler model and say why |
| Choices tuned on the final test | Run it once and log it in `DECISIONS.md` |
| Late rate drifts over time | Backtests and weekly monitoring |
| GitHub [disables schedules in public repositories after 60 quiet days](https://docs.github.com/en/enterprise-server@3.13/actions/how-tos/managing-workflow-runs-and-deployments/managing-workflow-runs/disabling-and-enabling-a-workflow) | Commit regularly; show the last run date in the app |
| The app [sleeps after 12 hours without visitors](https://discuss.streamlit.io/t/why-do-my-deployed-streamlit-apps-go-to-sleep-after-24-hours-and-how-can-i-prevent-it/123337) | Put screenshots in the README so reviewers see it anyway |
| An install [pulls dbt 2.0, whose Postgres support is not ready](https://github.com/dbt-labs/dbt-adapters/issues/2010) | Pin `dbt-core<2.0` |
| Free limits change | Everything also runs locally in Docker |
| Scope creep | Phase 7 stays locked until v2.0 |
| It looks like another Olist notebook | Lead with the replay, leakage rules, break-even and monitoring |

### Definition of done

A stranger can do all of this within ten minutes, without asking a question:

- Understand the problem and result from the first README paragraph
- Open the live app
- Run the project locally
- Find the baselines and break-even analysis in `EVALUATION.md`
- Find three trade-offs in `docs/ARCHITECTURE.md`

### Ways of working

- One issue per task, one branch and pull request per issue.
- Get each pull request reviewed before merging.
- Record choices and their reasons in `docs/DECISIONS.md`.
- Every Sunday, add five lines to `docs/JOURNAL.md`: shipped, broke, learned, next, hours.

### Sources

Checked on 8 December 2026.

- [Olist dataset on Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) and the [copy used for checks](https://github.com/dujiaying/olist)
- [Neon free plan limits](https://neon.com/faqs/free-plan-limits-and-quotas)
- [Supabase pricing](https://supabase.com/pricing.md)
- [Streamlit dependency files](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)
- [kagglehub authentication](https://raw.githubusercontent.com/Kaggle/kagglehub/main/README.md)
- [Gemini API rate limits](https://ai.google.dev/gemini-api/docs/rate-limits)
