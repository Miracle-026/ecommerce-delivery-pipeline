"""Read from Postgres. The app never writes."""

from datetime import date

import pandas as pd
import psycopg
import streamlit as st

from delay_ews.config import get_settings


# The data changes once a day, so ten minutes of caching saves almost every query.
# An error is not cached, so the app recovers as soon as the database does.
@st.cache_data(ttl="10m", show_spinner="Reading the database...")
def read(query: str, **values) -> pd.DataFrame:
    """Run one query. Values are passed separately from the SQL, never pasted into it."""
    # A new connection each time: Neon closes idle ones, and a cached connection would break.
    with psycopg.connect(get_settings().database_url, connect_timeout=10) as conn:
        # On Neon the app's role cannot write anyway. This protects a local database too.
        conn.read_only = True
        cursor = conn.execute(query, values)
        columns = [column.name for column in cursor.description]
        return pd.DataFrame(cursor.fetchall(), columns=columns)


def simulated_today() -> date:
    """The date the replay has reached. The app treats it as today."""
    reached = read("SELECT max(as_of_date) AS day FROM ops.pipeline_runs WHERE status = 'success'")
    if reached["day"][0] is None:
        st.warning("**The database is still empty.** The daily job has not filled it yet.")
        st.stop()
    return reached["day"][0]
