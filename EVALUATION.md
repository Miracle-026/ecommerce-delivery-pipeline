# Evaluation

**The model ranks risk well, but its percentages cannot be trusted when the late rate moves, and
acting on them often loses money.** On the final test, the riskiest 10% of orders were late 3.1
times as often as average. In the same test it predicted that 14.9% of orders would be late, and
only 3.6% were.

Every number here comes from the files in `reports/`, which the commands at the end create.

## Goals

| Goal | Pass mark | Result | |
| --- | --- | --- | --- |
| G1 Rank orders by risk | Lift of at least 2.0 in the riskiest 10%, averaged over the backtests | 2.5 | **Passed** |
| G2 XGBoost beats the simple baselines | Higher PR-AUC than both, in 2 of 3 backtests | 1 of 3 | **Failed**, so logistic regression ships |
| G3 Show when acting pays | Break-even table published, losing cases included | [See below](#when-does-acting-pay) | **Passed** |

## How it was tested

Each test trains only on orders delivered before its start date, then scores the orders bought
after it. A random split would let the model learn from the future.

All choices were made on the three backtests. The final test was run **once**, on 29 December
2026, after those choices were committed. Nothing was changed afterwards.

Accuracy is not reported. In the final test, calling every order "on time" would be 96% accurate
and find no late orders at all.

## How well does it rank?

![Lift by model and period](docs/images/lift.png)

PR-AUC, higher is better. Ranking at random scores the late rate itself.

| Orders bought | Late rate | Seller late rate | XGBoost | Logistic regression (shipped) |
| --- | --- | --- | --- | --- |
| Nov-Dec 2017 | 10.3% | 0.115 | 0.150 | **0.165** |
| Jan-Mar 2018 | 12.9% | 0.149 | **0.2742** | 0.2736 |
| Apr-May 2018 | 5.5% | 0.069 | 0.140 | **0.153** |
| Final test, Jun-Aug 2018 | 3.6% | 0.035 | 0.039 | **0.104** |

The shipped model in more detail:

| Orders bought | ROC-AUC | Late among riskiest 10% (precision) | Share of late orders found there (recall) | Lift |
| --- | --- | --- | --- | --- |
| Nov-Dec 2017 | 0.65 | 18.9% | 18% | 1.8 |
| Jan-Mar 2018 | 0.72 | 33.6% | 26% | 2.6 |
| Apr-May 2018 | 0.75 | 17.0% | 31% | 3.1 |
| Final test | 0.73 | 11.1% | 31% | 3.1 |

- **Why the simpler model won.** Both models were tuned the same way. The late rate and its causes
  change from month to month, and a flexible model can learn details of one period that do not
  hold in the next.
- **XGBoost ranked worse than chance on the final test** (ROC-AUC 0.47). We do not know why.
  Finding out would mean scoring that period again, so it is left as an open question.
- **PR-AUC cannot be compared between rows**, because it falls when fewer orders are late. Lift is
  the fairer comparison.

### What was tried

| Change | Logistic regression | XGBoost |
| --- | --- | --- |
| Best settings | 0.194 | 0.181 |
| + class weights | 0.186 | 0.178 |
| + platform late rate, last 14 days | 0.186 | 0.172 |
| + state late rate, last 30 days | 0.184 | **0.188**, kept |
| + seller's open orders | **0.197**, kept | 0.185 |

These are mean PR-AUCs over the backtests. A change was kept only if it raised the mean and helped
in at least two periods. All runs are in `reports/backtests.csv`, and in MLflow after
`make backtest`.

## Can the percentages be trusted?

Not when the late rate moves. Each dot is a tenth of the orders. On the dashed line, predictions
are exactly right.

![Predicted against actual late rate](docs/images/calibration.png)

| Orders bought | Predicted late | Actually late |
| --- | --- | --- |
| Nov-Dec 2017 | 4.1% | 10.3% |
| Jan-Mar 2018 | 12.8% | 12.9% |
| Apr-May 2018 | 14.0% | 5.5% |
| Final test | 14.9% | 3.6% |

The model learns the level of the recent past. After the bad months of February and March 2018
it kept expecting trouble that had already passed. The lines still rise from left to right, which
is why the ranking stays useful.

Four ways to correct the probabilities were compared on the backtests. The best on average was to
learn a correction on the last two months and then refit on everything (Brier score 0.0856,
against 0.0870 with no correction). It was the worst of the four in April-May 2018, the quiet
period.

## When does acting pay?

**All costs here are invented.** Olist publishes none. Acting is worth it when the probability of
lateness is above *action cost / (effectiveness x late cost)*, so the model flags orders above
that line.

The table shows the net value per 1,000 orders. Below zero, acting would have lost money.

| Action (cost) | Works | Late order costs | Flag above | Nov-Dec | Jan-Mar | Apr-May | Final test |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Early message (0.5) | 15% | 10 | 33% | 0 | 4 | -8 | -28 |
| | | 25 | 13% | 1 | 127 | -54 | -116 |
| | | 50 | 7% | 73 | 523 | 0 | -105 |
| Upgrade shipping (6) | 25% | 10 | never | 0 | 0 | 0 | 0 |
| | | 25 | 96% | 0 | 0 | 0 | 0 |
| | | 50 | 48% | 0 | -5 | -12 | -80 |
| | 50% | 10 | never | 0 | 0 | 0 | 0 |
| | | 25 | 48% | 0 | -5 | -12 | -80 |
| | | 50 | 24% | 0 | 256 | -242 | -702 |
| | 100% | 10 | 60% | 0 | -3 | -1 | -26 |
| | | 25 | 24% | 0 | 256 | -242 | -702 |
| | | 50 | 12% | 26 | 2,009 | -666 | -1,462 |

- **Acting paid clearly only in January to March 2018**, when many orders were late and the
  percentages happened to be right.
- **On the final test it never paid.** The model flagged 44% of orders at the 13% line, and only
  6% of those were late.
- **Sometimes the model was not needed.** When a late order costs 50, messaging *everyone* in
  November-December would have been worth 270, against 73 with the model.
- **So the list is best used by capacity:** look at the riskiest few that a team has time for. The
  fixed probability line should not be used on its own to spend money.

## What drives the scores?

Average size of each feature's push on the score, in log-odds (SHAP values, on the training data):

| Feature | Size | Riskier when |
| --- | --- | --- |
| Promised delivery window | 0.53 | it is short |
| Distance | 0.35 | it is long |
| Customer's state | 0.33 | for example Rio de Janeiro |
| Seller in the same state | 0.27 | it is not |
| Seller's open orders | 0.26 | there are many |
| Total freight | 0.22 | it is high |

The other 12 are in `reports/feature_importance.csv`. These are patterns, not proof of cause.

## Limits

- **Only delivered orders are scored.** An order that never arrived has no label.
- **The backtest figures are a little hopeful**, because the settings were chosen on them, and
  early exploration on the same periods shaped which settings were tried.
- **A leak was found and fixed before the final test.** The first version trained on overdue
  orders that only later data showed arriving. Fixing it cost about 0.006 of mean PR-AUC.
- **Four periods are few.** The differences between the two models are small in the backtests.
- **The data ends in 2018**, from one marketplace in Brazil.

## Run it yourself

On a local database only. The final test will refuse to run, because its result is saved.

```bash
make db-up history   # load everything and build the warehouse
make backtest        # compare the models
make calibrate       # calibration and break-even
make train           # fit and save the model
make charts          # redraw the charts
```
