"""Run dbt against the database named in DATABASE_URL.

Usage: python -m delay_ews.warehouse build [any other dbt options]
"""

import os
import subprocess
import sys
from pathlib import Path

from psycopg.conninfo import conninfo_to_dict

from delay_ews.config import get_settings

DBT_DIR = Path(__file__).parents[2] / "dbt"


def dbt_env(database_url: str) -> dict[str, str]:
    """Split the database URL into the variables that dbt/profiles.yml reads."""
    parts = conninfo_to_dict(database_url)
    return {
        "DBT_HOST": parts["host"],
        "DBT_PORT": str(parts.get("port", 5432)),
        "DBT_USER": parts["user"],
        "DBT_ENV_SECRET_PASSWORD": parts["password"],
        "DBT_DBNAME": parts["dbname"],
        "DBT_SSLMODE": parts.get("sslmode", "prefer"),
    }


def run_dbt(*args: str) -> int:
    """Run one dbt command and return its exit code. 0 means everything passed."""
    folders = ["--project-dir", str(DBT_DIR), "--profiles-dir", str(DBT_DIR)]
    env = os.environ | dbt_env(get_settings().database_url)
    return subprocess.run(["dbt", *args, *folders], env=env).returncode


if __name__ == "__main__":
    sys.exit(run_dbt(*sys.argv[1:]))
