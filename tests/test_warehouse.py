"""The dbt models, built from invented rows in a real Postgres."""

from datetime import date

import pytest

from delay_ews.ingest.replay import replay
from delay_ews.warehouse import dbt_env, run_dbt


def test_dbt_gets_its_connection_from_the_database_url():
    env = dbt_env("postgresql://me:secret@db.example:6543/shop?sslmode=require")
    assert env == {
        "DBT_HOST": "db.example",
        "DBT_PORT": "6543",
        "DBT_USER": "me",
        "DBT_ENV_SECRET_PASSWORD": "secret",
        "DBT_DBNAME": "shop",
        "DBT_SSLMODE": "require",
    }


@pytest.mark.integration
def test_every_model_builds_and_passes_its_tests(database, data_dir):
    replay(as_of=date(2018, 6, 6), data_dir=data_dir)
    assert run_dbt("build") == 0

    products = database.execute(
        "SELECT product_id, product_category, volume_cm3 FROM staging.stg_products ORDER BY 1"
    ).fetchall()
    assert products == [("p1", "perfumery", 2240), ("p2", "unknown", 3000)]
