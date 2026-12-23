import psycopg

from delay_ews.config import get_settings


def connect() -> psycopg.Connection:
    """Open a connection to the database named in DATABASE_URL."""
    return psycopg.connect(get_settings().database_url)
