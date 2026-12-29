"""Shared pieces: the labels, the file locations and the text a classifier may see."""

import re
from pathlib import Path

import pandas as pd

from delay_ews.ingest.download import DATA_DIR

ROOT = Path(__file__).parents[3]
LABELS_DIR = ROOT / "labels"  # in Git: ids and labels only, never review text
WORK_DIR = ROOT / "data" / "processed"  # not in Git: anything that holds review text

# The order matters. When two complaints weigh the same, the one listed first wins.
LABELS = (
    "late",
    "damaged",
    "wrong_item",
    "not_as_described",
    "service",
    "praise",
    "other",
)
COMPLAINTS = LABELS[:5]
LABEL_NAMES = {
    "late": "Late or not received",
    "damaged": "Damaged or faulty",
    "wrong_item": "Wrong or missing item",
    "not_as_described": "Not as described",
    "service": "Service problem",
    "praise": "Praise",
    "other": "Other",
}


def review_text(title: pd.Series, comment: pd.Series) -> pd.Series:
    """Join title and comment. The star rating is left out: only the words are classified."""
    title = title.fillna("").str.strip()
    comment = comment.fillna("").str.strip()
    joined = (title + ". " + comment).where(title != "", comment)
    return joined.str.replace(r"\s+", " ", regex=True)


def load_reviews(data_dir: Path = DATA_DIR) -> pd.DataFrame:
    """Every review whose comment has at least one letter: review_id, stars, text.

    A repeated review_id is one text that covers several orders, so it is kept once.
    """
    raw = pd.read_csv(data_dir / "olist_order_reviews_dataset.csv", dtype=str)
    has_words = raw["review_comment_message"].fillna("").str.contains(r"[^\W\d_]", regex=True)
    raw = raw[has_words].drop_duplicates("review_id")
    return pd.DataFrame(
        {
            "review_id": raw["review_id"],
            "stars": raw["review_score"].astype(int),
            "text": review_text(raw["review_comment_title"], raw["review_comment_message"]),
        }
    ).reset_index(drop=True)


def plain(text: str) -> str:
    """Lower case, letters and digits only. Two texts with the same result are duplicates."""
    return re.sub(r"[\W_]+", " ", text.lower()).strip()
