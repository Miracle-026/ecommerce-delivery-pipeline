import pytest

from delay_ews.db import connect


@pytest.mark.integration
def test_can_connect_and_run_a_query():
    with connect() as conn:
        row = conn.execute("SELECT 1").fetchone()
    assert row == (1,)
