"""The app's entry point: choose a page, run it, and explain any database problem.

Run it with: make app
"""

import logging
import sys
from pathlib import Path

import psycopg
import streamlit as st

# The project is normally installed by uv. This line lets a host that installs only the
# other packages find it too.
sys.path.append(str(Path(__file__).parents[1] / "src"))

st.set_page_config(page_title="Delivery delay early warning", page_icon="📦", layout="wide")

from delay_ews.reviews import topics  # noqa: E402  (needs the line above)

pages = [
    st.Page("overview.py", title="Overview", icon="📊", default=True),
    st.Page("risk.py", title="Risk", icon="⚠️"),
    st.Page("costs.py", title="Costs", icon="💰"),
    st.Page("monitoring.py", title="Monitoring", icon="🩺"),
]
# Hidden until reviews have been sorted, so visitors never see an empty page.
if topics.has_topics():
    pages.insert(3, st.Page("complaints.py", title="Complaints", icon="💬"))
page = st.navigation(pages, position="top")

# Every page reads the database, so problems are caught here, once. The real error goes to
# the log and not to the screen, because it can contain the database's address.
try:
    page.run()
except psycopg.OperationalError:
    logging.exception("database unreachable")
    st.error("**The database cannot be reached right now.** Please try again in a minute.")
    st.caption("It is a free database that sleeps when unused, so the first visit can be slow.")
except psycopg.errors.UndefinedTable:
    logging.exception("tables missing")
    st.warning("**The database is still empty.** The daily job has not filled it yet.")
