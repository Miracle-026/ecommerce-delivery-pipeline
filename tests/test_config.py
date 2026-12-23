import pytest

from delay_ews.config import get_settings


def test_missing_database_url_raises(monkeypatch):
    monkeypatch.setattr("delay_ews.config.load_dotenv", lambda: None)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        get_settings()
