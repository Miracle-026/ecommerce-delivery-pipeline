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
- **Each mart is analyzed as soon as it is built.** `analyze` tells Postgres how many rows a table
  has. Without it, a new database took over four minutes to build `ml_features`, because Postgres
  guessed that the tables were almost empty and chose a slow way to join them. Now it takes two
  seconds.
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

## Model
- **A training row is chosen by its delivery date, not its purchase date.** An order has a label
  only once it is delivered, so this is exactly what a real run on the cut-off day would have.
  Choosing by purchase date would use labels from the future.
- **Overdue orders that had not arrived by the cut-off are not used for training.** The first
  version used those that the full files show arriving later. That leaked: of 687 overdue orders
  on 1 November 2017 only 37 ever arrived, and nobody could tell which 37 that day. Leaving them
  out lowered the mean PR-AUC by about 0.006. Counting all 687 as late was also tried. It scored
  lower still, because most of them were lost, which is a different problem from late.
- **Only delivered orders are scored.** An order that never arrives has no label, so no result
  here says how the model treats lost parcels.
- **Backtest code cannot load the final test period.** `load_orders` leaves out purchases
  from 1 June 2018 unless a caller asks for them, and only the final test does.
- **Evaluation refuses to run until the database holds all history** (`make history`, local
  only). On 31 May 2018 a May order has a label only if it was fast or already late.
- **The baselines are the overall late rate, the seller's late rate and logistic regression.**
  Giving every order the same risk has a PR-AUC equal to the late rate and a lift of 1, so
  the `late_rate` column is that baseline.
- **Skewed numbers are logged for logistic regression.** A few very heavy or expensive orders
  would otherwise decide the weights.
- **Rule for keeping a change: a better mean PR-AUC over the three backtests, and better in at
  least two of them.** One lucky period is not enough.
- **Logistic regression ships, because XGBoost failed G2.** Both models were tuned in the same
  way. XGBoost had the higher PR-AUC in only one of three periods, and by 0.0006 (0.150, 0.274
  and 0.140, against 0.165, 0.274 and 0.153). The simpler model is also easier to explain and
  needs no extra package.
- **`seller_open_orders` joins `ml_features`. The other two experiments do not.** It raised the
  mean PR-AUC from 0.194 to 0.197 and helped in two of three periods. That is a small gain, kept
  because the rule says so. Recent late rates for the platform and the state made logistic
  regression worse. They stay in `int_recent_history`, a view, so the experiment can be repeated.
- **An open order that will be canceled still counts as open.** Nobody knew that at the time.
- **No class weights.** They lowered the mean PR-AUC for logistic regression and for XGBoost,
  and they distort probabilities.
- **MLflow keeps its history in `mlflow.db` on the laptop.** The results that matter are also
  written to `reports/`, which is in Git. MLflow and XGBoost are development tools only, so
  the daily job does not install them.
- **Calibrate on the last two months, then refit on everything.** An older model is scored on
  the last two months to learn an S-shaped correction, as the PRD asks. The model is then fitted
  again on all training rows and keeps that correction. The refit is our addition. Without it
  the model never learns from its newest data, and the mean PR-AUC falls from 0.197 to 0.173.
- **This method was chosen by the same rule: better on average and in two of three periods.** Its
  mean Brier score is 0.0856, against 0.0870 with no correction and 0.0865 for the sigmoid and
  isotonic versions without a refit. It was worse in April-May 2018.
- **The probabilities are still only rough.** The model predicted 4% late when 10% were (Nov-Dec
  2017), and 14% when 5.5% were (Apr-May 2018). A correction learned from the last two months is
  wrong as soon as the late rate moves. The ranking is more reliable than the percentage.
- **The model choice does not depend on the calibration choice.** Logistic regression beats
  XGBoost on PR-AUC in two of three periods with the refit, and in all three without it. XGBoost
  has a slightly better mean Brier score (0.0853), but the PRD decides G2 on PR-AUC.
- **An order is flagged above 13.3%**, where a cheap early message breaks even: 0.5 / (15% x 25).
  The threshold comes from the assumed costs. It was not tuned on results.
- **The correction is built into the model's weights.** It is slope x score + shift, and the
  score is a weighted sum, so both fit in one plain pipeline. A test checks that this gives the
  same probabilities as the two separate steps used in the backtests.
- **SHAP values use the exact formula for a linear model**, weight x (input - average input). A
  test compares them with the SHAP library. The app then needs no extra package.
- **The saved model is committed.** It is 12 KB, and the daily job needs it.

### Fixed before the final test
- **Model:** logistic regression, `alpha=100`, the PRD's features plus `seller_open_orders`.
- **Probabilities:** corrected on the last two months, then refitted on everything.
- **Flag:** above 13.3%.
- **File:** `models/risk_model.joblib`, version `logistic-2018-06-01`. The final test loads this
  file and does not fit it again.
- **Expected:** weaker precision, because the PRD already shows a lower late rate for June to
  August. This was known, and no choice was changed because of it.

### Final test log
- **Run once, on 29 December 2026**, on 18,603 orders bought from June to August 2018. Results are
  in `reports/final_test.json`, and `make final-test` refuses to run while that file exists.
- **Result:** lift 3.1, PR-AUC 0.104, ROC-AUC 0.73. The probabilities were about four times too
  high (14.9% predicted, 3.6% late), so acting on them would have lost money in every case where
  the model flagged anything.
- **Nothing was changed afterwards.** XGBoost did much worse than in the backtests (ROC-AUC 0.47).
  We have not looked into why, because that would mean scoring this period again.

## Scoring, app and monitoring
- **An order is scored once per model version, and the score never changes.** Monitoring must
  compare outcomes with what the model said at the time. A new model version adds its own rows.
- **Only orders bought from 1 June 2018 are scored.** The model was trained on earlier ones, so
  scores for them would look better than they are.
- **Scoring picks up every new order that has no score yet**, not just the last day's. A failed
  day is then repaired by the next run, as in the replay.
- **`scored_as_of` stores the simulated date.** It shows when a score was made after the fact,
  for example when several days were loaded in one jump.
- **The overview groups orders by delivery date.** Of last week's purchases only the fast ones
  have arrived, so grouping by purchase date would always make the newest weeks look best.
- **Expected late orders = a group's deliveries x the overall late rate.** A route or seller ranks
  by how far it is above that. The method does not adjust for distance.
- **The app answers with SQL on the marts, cached for ten minutes.** No extra summary tables are
  needed at this size. An error is never cached, so the app recovers with the database.
- **A new database connection for each uncached query.** Neon closes idle connections, and a stored
  one would then fail.
- **Database errors are shown as one plain message.** The full text goes to the log only, because it
  can name the server.
- **Streamlit and Plotly are normal dependencies.** Community Cloud reads the one `uv.lock`. The
  daily job installs them too and does not use them, which costs it a few seconds.
- **The risk page asks how many orders the team can check**, starting at the riskiest 10%. The
  ranking held up in every test and the percentages did not, so the 13.3% line is shown only as a
  count. A warning with the final test's figures stays at the top.
- **Explanations are calculated in the app, not stored.** The formula takes milliseconds, and the
  saved model already has to be loaded for the what-if form.
- **The what-if form works out "same state" and freight / price itself**, so nobody can enter an
  impossible order.
- **The cost page always shows every period side by side**, not one at a time. Acting paid in one
  backtest and lost money in others, and a period menu would make it easy to miss that.
- **`reports/backtest_scores.csv` counts orders by score.** The page can then try any costs without
  fitting models. A test checks that it repeats the published break-even table.
- **The final test appears as one saved result, not as a slider.** Trying many thresholds on it
  would be tuning on it.
- **A week is judged only when at most 2% of its orders are still open.** On-time orders arrive
  first, so a young week always shows too few late ones. This takes about a month. The cost
  page's live figures follow the same rule.
- **Monitoring counts delivered orders only**, like the final test, so the two can be compared.
  Overdue orders that never arrived have no label and are shown in their own column.
- **`risk_by_week` is a view.** Scoring runs after dbt, so a table would miss the newest scores.
- **Monitoring never feeds back into the model.** June to August 2018 is also the final test period.
- **The run history on the page leaves out error texts**, because the app is public.

## Reviews: classifiers
- **The rule for choosing was fixed before any label existed.** The LLM is used only if its macro-F1 on
  the development half is at least 0.05 higher. It needs a key, a provider and tokens, so a tie goes to
  the simple classifier. The locked half is scored once and only reports.
- **Macro-F1, not accuracy.** It counts every label equally, so doing well on praise cannot hide failing
  on a rare complaint.
- **Every score has a 95% range.** With about 200 reviews, a small gap between two classifiers can be luck.
- **The simple classifier is word and letter groups with logistic regression, and is not tuned.** On the
  development half each review is labelled by a model that did not see it. The LLM's development score is
  a little flattering, because the prompt can be changed after reading its mistakes there.
- **`gemini-3.5-flash-lite`, called with plain HTTPS.** It is Google's small, cheap model with a free tier.
  One short function is easier to explain and replace than a package.
- **25 reviews per request.** Google does not publish the free daily limit, and limits count requests.
  One bad answer costs a retry of 25.
- **An answer must label every review exactly once with a known label**, or it is asked again, three times
  at most. The API is asked for this shape, and the code still checks it.
- **Each answer is saved with the model and a fingerprint of the prompt.** A stopped run continues, and an
  edited prompt never reuses old answers. Rejected answers count towards the cost.
- **CI repeats the published scores from saved predictions**, so it needs no key and costs nothing.

## Reviews: in the app
- **The topics are a dbt seed, a CSV in Git, not something the daily job works out.** The reviews are all
  from the past, so they need sorting once. The job then needs no key and cannot fail because of Google.
- **`fct_reviews` holds only reviews the replay has reached**, because it starts from `raw`. The seed covers
  all dates and is never shown directly.
- **Only reviews with 1 to 3 stars are sorted.** Happier ones are nearly all praise and would more than
  double the requests. A complaint inside a 4-star review is therefore missed.
- **Expected complaints = a group's reviews x the overall complaint rate**, the same idea as the overview.
- **The page stays hidden until the seed has rows**, so merging the code changes nothing for visitors.

## Release
- **`make demo` runs everything in Docker.** A stranger needs no Python or uv. Python work still uses
  `make db-up` and `uv run`, which is faster when code changes often.
- **One image for the pipeline and the app.** They share the same code and packages. Two smaller images
  would mean two builds to keep in step.
- **The demo stops at 31 July 2018.** By then June has settled, so the monitoring page has something
  to show.
- **The app in Docker is open to this computer only** (`127.0.0.1`), not to the whole network.
- **CI builds the image but does not run the demo**, because CI never downloads the real data.

## Reviews: labels
- **One label per review: the main complaint.** Several labels would say more, but take longer to give
  and are harder to score. The rules for unclear reviews are in [LABELLING.md](LABELLING.md).
- **400 reviews, drawn at random within each star rating, with low ratings drawn more often.** A plain
  random sample would be about half praise, with only a few of each complaint. The cost: scores on this
  sample describe this mix, not all reviews.
- **Half are locked away before any label exists.** Every block of 20 has the same mix, so stopping at
  300 is still balanced.
- **The star rating is hidden from the author and from both classifiers.** All of them then judge the
  same thing, the words.
- **Git holds review ids and labels, never review text.** Anyone can join them to the public files.
- **A labelling page instead of Label Studio.** It is one offline file with nothing to install, and it
  works for one person and one question per review. Label Studio is worth it for a team.
- **Claude translated the 400 reviews, not Argos Translate.** The PRD asks for a different tool from the
  classifier, which is Gemini. Argos could not be downloaded where this was built. A translation cannot
  be repeated exactly, so the Portuguese is always shown beside it.
- **A known weakness: Claude also wrote the labelling rules and the first prompt after reading the
  sample to translate it.** The locked reviews were therefore seen, though no label existed and none
  was suggested. The prompt repeats the rules and quotes no review.

## Differences from the PRD's figures

| Check | PRD | Official files | Cause |
|---|---|---|---|
| Repeated review_id | 827 | 814 | Official file has 99,224 reviews; the PRD's copy had 100,000 |
| 1-2 stars, late / on time | 63% / 10% | 62% / 9% | Same |
| Routes | 409 | 410 | Seller of the most expensive item, not the first listed |
| All orders on the top 20% of routes | 94% | 95% | Same |

All other figures match. No conclusion changes.
