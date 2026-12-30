"""Sorting all low-rated reviews, and when the app may show them."""

import json

import pandas as pd
import pytest

from delay_ews.reviews import evaluate, topics
from delay_ews.reviews.data import LABELS

REVIEWS = pd.DataFrame(
    {
        "review_id": ["z", "a", "happy"],
        "stars": [1, 3, 5],
        "text": ["não chegou", "veio quebrado", "bom"],
    }
)
TRAIN = pd.DataFrame(
    {"text": ["não chegou ainda", "chegou quebrado"] * 5, "label": ["late", "damaged"] * 5}
)


@pytest.fixture
def seed(tmp_path, monkeypatch):
    path = tmp_path / "review_labels.csv"
    path.write_text("review_id,topic\n")
    monkeypatch.setattr(topics, "SEED", path)
    monkeypatch.setattr(evaluate, "TEST", tmp_path / "review_test.json")
    monkeypatch.setattr(topics, "load_reviews", lambda: REVIEWS)
    monkeypatch.setattr(topics, "load_labelled", lambda split: TRAIN)
    monkeypatch.setattr(
        topics, "classify", lambda rows: pd.Series("service", index=rows["review_id"])
    )
    return path


def test_topics_wait_for_the_locked_test(seed):
    with pytest.raises(SystemExit, match="review-test"):
        topics.main()


@pytest.mark.parametrize(
    ("chosen", "expected"),
    [("baseline", "a,damaged\nz,late\n"), ("llm", "a,service\nz,service\n")],
)
def test_the_chosen_classifier_sorts_low_ratings_and_opens_the_page(seed, chosen, expected):
    assert not topics.has_topics()
    evaluate.TEST.write_text(json.dumps({"chosen": chosen}))
    topics.main()
    assert seed.read_text() == "review_id,topic\n" + expected
    assert topics.has_topics()


def test_the_seed_in_git_uses_only_known_labels():
    table = pd.read_csv(topics.SEED)
    assert list(table.columns) == ["review_id", "topic"]
    assert table["review_id"].is_unique and set(table["topic"]) <= set(LABELS)
