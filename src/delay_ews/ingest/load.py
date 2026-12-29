"""Read the Olist CSV files and write rows into the raw tables."""

from dataclasses import dataclass
from functools import cache
from pathlib import Path

import pandas as pd
import psycopg
from psycopg import sql

# Each raw table and the columns that identify one row.
TABLE_KEYS = {
    "customers": ("customer_id",),
    "sellers": ("seller_id",),
    "products": ("product_id",),
    "geolocation": ("geolocation_zip_code_prefix",),
    "orders": ("order_id",),
    "order_items": ("order_id", "order_item_id"),
    "order_reviews": ("review_id", "order_id"),
}

# Only the times that the replay rules compare. Postgres converts every other column.
TIME_COLUMNS = {
    "orders": [
        "order_purchase_timestamp",
        "order_approved_at",
        "order_delivered_carrier_date",
        "order_delivered_customer_date",
        "order_estimated_delivery_date",
    ],
    "order_reviews": ["review_answer_timestamp"],
}


@dataclass(frozen=True)
class Counts:
    inserted: int = 0
    updated: int = 0
    unchanged: int = 0

    def __add__(self, other: "Counts") -> "Counts":
        return Counts(
            self.inserted + other.inserted,
            self.updated + other.updated,
            self.unchanged + other.unchanged,
        )


@cache  # replaying several days reads the files once
def read_files(data_dir: Path) -> dict[str, pd.DataFrame]:
    """Read one frame per raw table. Everything stays text except the replay times."""
    files = {}
    for table in TABLE_KEYS:
        # Only an empty cell is missing. A review that just says "NA" is still a review.
        frame = pd.read_csv(
            data_dir / f"olist_{table}_dataset.csv",
            dtype=str,
            keep_default_na=False,
            na_values=[""],
        )
        for column in TIME_COLUMNS.get(table, []):
            frame[column] = pd.to_datetime(frame[column], format="%Y-%m-%d %H:%M:%S")
        files[table] = frame
    files["geolocation"] = one_point_per_postcode(files["geolocation"])
    return files


def one_point_per_postcode(points: pd.DataFrame) -> pd.DataFrame:
    """Drop points outside Brazil, then take the median point of each postcode prefix."""
    points = points.astype({"geolocation_lat": float, "geolocation_lng": float})
    in_brazil = points["geolocation_lat"].between(-34, 5.5) & points["geolocation_lng"].between(
        -74, -34.7
    )
    medians = points[in_brazil].groupby("geolocation_zip_code_prefix")[
        ["geolocation_lat", "geolocation_lng"]
    ]
    return medians.median().round(6).reset_index()


def upsert(conn: psycopg.Connection, table: str, rows: pd.DataFrame) -> Counts:
    """Insert new rows and update changed ones. Unchanged rows are not written at all.

    Rows are first copied into a temporary table, because COPY is far faster than
    many single inserts. One INSERT ... ON CONFLICT then moves them into the raw table.
    """
    keys = [sql.Identifier(name) for name in TABLE_KEYS[table]]
    values = [sql.Identifier(name) for name in rows.columns if name not in TABLE_KEYS[table]]
    names = {
        "target": sql.Identifier("raw", table),
        "staged": sql.Identifier(f"staged_{table}"),
        "columns": sql.SQL(", ").join(map(sql.Identifier, rows.columns)),
        "keys": sql.SQL(", ").join(keys),
    }

    conn.execute(
        sql.SQL("CREATE TEMP TABLE {staged} (LIKE {target}) ON COMMIT DROP").format(**names)
    )
    # Postgres needs None for a missing value, not the NaN or NaT that pandas uses.
    clean = rows.astype(object).where(rows.notna(), None)
    with conn.cursor().copy(
        sql.SQL("COPY {staged} ({columns}) FROM STDIN").format(**names)
    ) as copy:
        for row in clean.itertuples(index=False, name=None):
            copy.write_row(row)

    # "excluded" is the incoming row. COALESCE keeps the stored value when the incoming one
    # is empty, so a filled value never becomes empty again.
    merged = sql.SQL(", ").join(
        sql.SQL("COALESCE(excluded.{0}, stored.{0})").format(name) for name in values
    )
    inserted, updated = conn.execute(
        sql.SQL(
            """
            WITH written AS (
                INSERT INTO {target} AS stored ({columns})
                SELECT {columns} FROM {staged}
                ON CONFLICT ({keys}) DO UPDATE
                SET ({values}) = ROW({merged})
                WHERE ({stored_values}) IS DISTINCT FROM ({merged})
                RETURNING old.{first_key} IS NULL AS is_new
            )
            SELECT count(*) FILTER (WHERE is_new), count(*) FILTER (WHERE NOT is_new)
            FROM written
            """
        ).format(
            **names,
            values=sql.SQL(", ").join(values),
            merged=merged,
            stored_values=sql.SQL(", ").join(sql.SQL("stored.{}").format(name) for name in values),
            first_key=keys[0],
        )
    ).fetchone()
    return Counts(inserted, updated, len(rows) - inserted - updated)
