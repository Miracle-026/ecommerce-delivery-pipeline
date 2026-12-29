# Model card: late-delivery risk

| | |
| --- | --- |
| Version | `logistic-2018-06-01` |
| Type | Logistic regression, one scikit-learn pipeline (`risk_model.joblib`) |
| Predicts | The probability that an order arrives after its estimated date |
| When | At purchase, before anything is shipped |
| Trained on | 75,162 orders bought from 1 January 2017 and delivered before 1 June 2018 |
| Late in training | 7.1% |
| Flags an order | Above 13.3%, the break-even point of a cheap early message |

## What it is for
Ranking new orders so that an operations team can look at the riskiest ones first. It is a
portfolio project on public data. Nobody has used it to make a real decision.

It should **not** be used to judge a seller or a customer, or to promise a saving.

## What it uses
18 facts known at purchase: the promised window, the route, the basket, the time of purchase and
the seller's record. The full list is in `risk_model.json`. The five that move scores the most
are the promised window, the distance, the customer's state, whether the seller is in the same
state, and how many orders the seller already has open.

These are patterns, not causes. A short promised window goes with more late deliveries, but this
does not prove that a longer one would make a given parcel arrive sooner.

## How well it ranks
On three backtests, each trained only on orders delivered before the period began:

| Orders bought | Late rate | PR-AUC | ROC-AUC | Late among riskiest 10% | Lift |
| --- | --- | --- | --- | --- | --- |
| Nov-Dec 2017 | 10.3% | 0.165 | 0.65 | 18.9% | 1.8 |
| Jan-Mar 2018 | 12.9% | 0.274 | 0.72 | 33.6% | 2.6 |
| Apr-May 2018 | 5.5% | 0.153 | 0.75 | 17.0% | 3.1 |

It was chosen over XGBoost, which was better in only one of the three periods.

On the final test, run once after every choice was fixed (18,603 orders, June to August 2018):
late rate 3.6%, PR-AUC 0.104, ROC-AUC 0.73, 11.1% late among the riskiest 10%, lift 3.1.

## Limits
- **The percentages drift.** The late rate moves between about 1% and 19% a month. The model
  predicted 4% when 10% were late, and 14.9% when 3.6% were (the final test). Trust the order of
  the list, not the exact number. In a quiet period the 13.3% flag marks far too many orders.
- **Most late orders are not in the riskiest 10%.** That group held 18% to 31% of them.
- **Undelivered orders are left out** of training and scoring, because they have no label. The
  model says nothing about lost parcels.
- **Data ends in 2018** and covers one Brazilian marketplace. There is no automatic retraining.
- **The settings were chosen on these same backtests**, so their figures are a little hopeful.

## Using it
Load it with scikit-learn 1.10.0, the version in `uv.lock`. Only load model files you trust:
opening a `.joblib` file can run code. `make train` rebuilds it, and gives the same file from
`make load` as from the full history.
