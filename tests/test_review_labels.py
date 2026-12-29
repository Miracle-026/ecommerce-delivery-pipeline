"""The labelling sample, the page and the checks on the labels. No real review is used."""

import json
import re

import pandas as pd
import pytest

from delay_ews.reviews.data import LABELS, load_reviews
from delay_ews.reviews.label_page import build_page
from delay_ews.reviews.labels import FIRST_ROUND, check_labels
from delay_ews.reviews.sample import SAMPLE, choose


@pytest.fixture
def reviews():
    """200 invented reviews for each star rating."""
    pairs = [(stars, n) for stars in range(1, 6) for n in range(200)]
    rows = [(f"r{stars}-{n}", stars, f"texto {stars} {n}") for stars, n in pairs]
    return pd.DataFrame(rows, columns=["review_id", "stars", "text"])


def test_every_block_has_the_same_mix(reviews):
    sample = choose(reviews, blocks=10).merge(reviews, on="review_id")
    assert len(sample) == 200 and sample["review_id"].is_unique
    for start in range(0, 200, 20):
        block = sample.iloc[start : start + 20]
        assert block["stars"].value_counts().to_dict() == {1: 7, 2: 4, 3: 3, 4: 2, 5: 4}
        assert 9 <= (block["split"] == "test").sum() <= 11
    assert (sample["split"] == "test").sum() == 100


def test_the_same_text_is_never_in_both_halves(reviews):
    copies = reviews.assign(review_id="copy-" + reviews["review_id"], text=reviews["text"] + "!!")
    sample = choose(pd.concat([reviews, copies]), blocks=10)
    assert not sample["review_id"].str.startswith("copy-").any()


def test_the_committed_sample_holds_no_review_text():
    sample = pd.read_csv(SAMPLE)
    assert list(sample.columns) == ["position", "review_id", "split", "second_round"]
    assert sample["split"].value_counts().to_dict() == {"dev": 200, "test": 200}
    assert sample["second_round"].sum() == 50
    assert sample.loc[sample["second_round"], "position"].max() <= 300


def test_load_reviews_skips_empty_comments_and_repeats(tmp_path):
    (tmp_path / "olist_order_reviews_dataset.csv").write_text(
        "review_id,order_id,review_score,review_comment_title,review_comment_message\n"
        "a,1,5,Bom,chegou  bem\n"
        "a,2,5,Bom,chegou  bem\n"
        "b,3,1,,...\n"
        "c,4,1,Ruim,\n"
        "d,5,2,,quebrado\n"
    )
    loaded = load_reviews(tmp_path)
    assert dict(zip(loaded["review_id"], loaded["text"], strict=True)) == {
        "a": "Bom. chegou bem",
        "d": "quebrado",
    }


def test_the_page_escapes_reviews_and_hides_the_stars():
    sample = pd.DataFrame({"review_id": ["a"], "second_round": [True]})
    reviews = pd.DataFrame({"review_id": ["a"], "stars": [1], "text": ["</script><b>oi"]})
    page = build_page(sample, reviews, {"a": "hi"})
    assert "</script><b>" not in page
    embedded = json.loads(re.search(r"const REVIEWS = (.*);\n", page).group(1))
    assert embedded == [{"id": "a", "pt": "</script><b>oi", "en": "hi", "again": True}]
    assert "stars" not in page


SMALL = pd.DataFrame({"position": [1, 2], "review_id": ["a", "b"], "split": ["dev", "test"]})


@pytest.mark.parametrize(
    ("ids", "labels", "message"),
    [
        (["a", "a"], ["late", "late"], "twice"),
        (["a", "b"], ["late", "lat"], "Unknown labels"),
        (["a", "x"], ["late", "late"], "not in the sample"),
    ],
)
def test_mistakes_in_the_labels_file_are_named(ids, labels, message):
    table = pd.DataFrame({"review_id": ids, "label": labels, "unsure": False})
    with pytest.raises(ValueError, match=message):
        check_labels(table, SMALL)


def test_the_real_labels_file_is_valid_once_it_exists():
    if not FIRST_ROUND.exists():
        pytest.skip("no labels yet")
    labelled = check_labels(pd.read_csv(FIRST_ROUND), pd.read_csv(SAMPLE))
    assert set(labelled["label"]) <= set(LABELS)
