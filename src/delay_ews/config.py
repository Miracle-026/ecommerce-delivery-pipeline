import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

MODEL_DIR = Path(__file__).parents[2] / "models"


@dataclass(frozen=True)
class Settings:
    database_url: str


def get_settings() -> Settings:
    """Read settings from the environment, loading .env first if it exists."""
    load_dotenv()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Copy .env.example to .env and fill it in.")
    return Settings(database_url=url)
