# Architecture

One scheduled job reveals the past one day at a time, and everything else reads from Postgres.

```mermaid
flowchart TD
    kaggle["Olist files on Kaggle"] --> replay

    subgraph job["Daily job (GitHub Actions)"]
        replay["1. Replay one day<br/>Python"] --> dbt["2. Build and test<br/>dbt"] --> score["3. Score new orders<br/>Python"]
    end

    subgraph pg["Postgres (Neon, or Docker on a laptop)"]
        raw[("raw + ops<br/>source rows, run log")]
        marts[("marts<br/>facts, features, scores")]
    end

    replay -->|upserts| raw
    raw --> dbt
    dbt -->|rebuilds| marts
    marts -->|features| score
    score -->|adds scores| marts
    marts --> app["Streamlit app<br/>read-only login"]
    raw -->|run log only| app

    train["Training, by hand<br/>on a local database"] -->|saved model in Git| score
```

## What each part does

| Part | Job | Code |
| --- | --- | --- |
| Replay | Loads only what was known at the end of the simulated day, in one transaction | `src/delay_ews/ingest/` |
| `raw`, `ops` | Source rows as they arrived, and one row for every run | `sql/` |
| dbt | Cleans, builds facts, dimensions and model features, then tests them | `dbt/` |
| Scoring | Gives each new order one score, which never changes | `src/delay_ews/model/score.py` |
| App | Four pages that only read | `app/` |
| Training | Backtests, calibration and the saved model. Not part of the daily job | `src/delay_ews/model/` |

## What happens when something fails

| Failure | Result |
| --- | --- |
| The replay breaks half-way | Its transaction is undone, the run is marked failed, and the next run retries that day |
| The same day runs twice | No data row changes. The second run is logged with nothing inserted or updated |
| Two runs start together | A database lock makes the second one wait |
| A dbt test fails | The job stops before scoring. The next run catches up on orders without a score |
| The database is down | The app shows one plain message and recovers by itself |

## Trade-offs

The full list is in [DECISIONS.md](DECISIONS.md). These are the ones that shape the system.

### 1. Compare everything each day, instead of loading only new events
Every run works out the full picture for its date and writes only the differences.

- **Gain:** running a day twice is safe, and a run repairs any gap left by an earlier one.
- **Cost:** it reads all the files every time. That takes about five seconds a day for 99,441 orders.
- **Change it when** the files no longer fit in memory. Then load by event date, and keep a wider
  comparison for repairs.

### 2. GitHub Actions, instead of Airflow
- **Gain:** nothing to host or pay for. The steps run in a fixed order, so one job is enough.
- **Cost:** the start time is not exact, there is no view across many jobs, and GitHub turns schedules
  off in public repositories after 60 quiet days.
- **Change it when** several pipelines depend on each other.

### 3. Rebuild the marts in full, instead of adding to them
- **Gain:** a table always matches its SQL, and a changed rule fixes old rows too.
- **Cost:** the work grows with all of history, not with the day. Today it takes about ten seconds,
  tests included.
- **Change it when** the build no longer fits the job's 10-minute limit. Make `fct_orders` incremental
  first.

### 4. Score once a day, instead of on request
- **Gain:** no server to run. Each score is stored, so later outcomes are compared with what the model
  really said.
- **Cost:** an order can wait up to a day for its score. That is too late to change a same-day dispatch.
- **Change it when** the shop needs the answer at checkout. Then serve the same saved pipeline from an API.

### 5. Logistic regression, instead of XGBoost
- **Gain:** it had the better PR-AUC in two of three backtests, and each score is a simple sum that can be
  explained.
- **Cost:** it cannot learn on its own that two facts matter only together.
- **Change it when** another model wins by the same rule. See [EVALUATION.md](../EVALUATION.md).

### 6. No foreign keys in `raw`
- **Gain:** one orphan row cannot block a whole day's load.
- **Cost:** Postgres does not catch orphans, so dbt relationship tests do it after loading.

## Security

- The pipeline signs in as `pipeline_rw`. The public app signs in as `app_ro`, which can only read `marts`
  and `ops`.
- Passwords live in `.env`, which Git ignores, and in GitHub and Streamlit secrets.
- CI uses a temporary database with invented rows. It has no Neon password.
