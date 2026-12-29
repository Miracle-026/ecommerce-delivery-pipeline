# Delivery Delay Early-Warning System

Online shops usually learn that a parcel is late after it is late. This project scores each new order for
the risk of late delivery at the moment of purchase, so a team can look at the riskiest ones first. It
replays 99,441 real orders from Olist, a Brazilian marketplace, one day at a time.

**[Open the live app](https://ecommerce-delivery-pipeline-2rejbnpahgge8gmtqv3ut4.streamlit.app/)**. It is on free hosting and sleeps when nobody uses it, so it can take a
minute to wake up.

**The result: it ranks orders well, but its percentages should not be used to spend money.** These are from
a final test on 18,603 orders, run once after every choice was fixed:

| | |
| --- | --- |
| Late among the riskiest 10% of orders | **11.1%**, against 3.6% overall (3.1 times as many) |
| Late orders found in that 10% | 31% |
| Average risk predicted, against the real late rate | 14.9%, against 3.6% |
| Did paying to act on flagged orders make money? | **Never on this test**, with any of the costs tried. The costs are my assumptions |

XGBoost lost to logistic regression in two of three backtests, so the simpler model ships.
[EVALUATION.md](EVALUATION.md) has the baselines, the backtests and the losing cases.

![The risk page: new orders ranked by risk, with the reasons behind one score](docs/images/app-risk.png)

## What it shows

- **A pipeline that can be rerun.** Running a day twice changes no data row, and a failed run leaves nothing
  half-loaded.
- **No leaking from the future.** The database only ever holds what was known on the simulated day. A
  [test](docs/LEAKAGE.md) rebuilds seller histories from past rows only and compares them.
- **Honest evaluation.** Three backtests in time order, one final test, and the goal that failed is
  reported as failed.
- **Monitoring.** Scores never change after they are made, and are compared with what really happened.

| When does acting pay? | Is the model still any good? |
| --- | --- |
| ![The cost page](docs/images/app-costs.png) | ![The monitoring page](docs/images/app-monitoring.png) |

## Run it

You need [Docker](https://docs.docker.com/get-started/get-docker/) and Git. No accounts or keys. On Windows,
use WSL.

```bash
git clone https://github.com/Miracle-026/ecommerce-delivery-pipeline.git
cd ecommerce-delivery-pipeline
cp .env.example .env
docker compose --profile demo up --build
```

Wait for `You can now view your Streamlit app`, then open <http://localhost:8501>. This took about 3 minutes
on a cloud machine with a fast connection. It downloads the data (43 MB), loads it up to 31 July 2018,
builds and tests the warehouse, and scores the orders since June. Press Ctrl+C to stop.

If port 5432 is already in use, change `POSTGRES_PORT` in `.env`.

<details>
<summary>Work on the code</summary>

This also needs [uv](https://docs.astral.sh/uv/) and `make`. On a new database:

```bash
make db-up load      # start Postgres and load everything known on 31 May 2018
make daily DAYS=8    # replay eight days, build the warehouse, score the new orders
make app             # open the app

make lint test test-integration
```

The commands for the model experiments are at the end of [EVALUATION.md](EVALUATION.md).
</details>

## How it works

```mermaid
flowchart LR
    olist["Olist files"] --> replay["Replay one day<br/>Python"] --> db[("Postgres")]
    db <--> dbt["Build and test<br/>dbt"]
    db <--> score["Score new orders<br/>scikit-learn"]
    db --> app["App<br/>Streamlit"]
```

GitHub Actions runs the replay, dbt and scoring in that order. The app has a login that can only read.

| Read | For |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | The design, what happens when it fails, and six trade-offs |
| [Evaluation](EVALUATION.md) | How good the model is, and when acting pays |
| [Model card](models/model_card.md) | What the model may and may not be used for |
| [Leakage](docs/LEAKAGE.md) | How the future is kept out |
| [Decisions](docs/DECISIONS.md) | Every choice and its reason |

## Limits

- The data ends in 2018 and covers one marketplace.
- The model learns the late rate of the recent past, so its percentages go wrong when that rate moves.
- It says nothing about parcels that never arrive.

## Credits

Data: [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce),
licensed [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) (non-commercial). The data is
downloaded when you run the project and is not stored here. Olist has no part in this project.
