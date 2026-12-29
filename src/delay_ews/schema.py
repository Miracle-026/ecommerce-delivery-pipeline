"""Create the database schemas and tables. Safe to run again."""

import argparse
import logging
from pathlib import Path

import psycopg

from delay_ews.db import connect

logger = logging.getLogger(__name__)

SQL_DIR = Path(__file__).parents[2] / "sql"
SCHEMAS = "001_schemas.sql"
TABLES = ["004_tables.sql", "005_predictions.sql"]


def create_tables(conn: psycopg.Connection, *, tables_only: bool = False) -> None:
    """Run the SQL files in one transaction, so a failure creates nothing.

    On Neon use tables_only: the admin already made the schemas there, and
    pipeline_rw is not allowed to create schemas.
    """
    files = TABLES if tables_only else [SCHEMAS, *TABLES]
    with conn.transaction():
        for name in files:
            conn.execute((SQL_DIR / name).read_text())
            logger.info("ran file=%s", name)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tables-only", action="store_true", help="skip the schemas (for Neon)")
    args = parser.parse_args()
    with connect() as connection:
        create_tables(connection, tables_only=args.tables_only)
