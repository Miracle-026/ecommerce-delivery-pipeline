"""The classifiers and their scores, with invented reviews and a pretend LLM."""

import json

import pandas as pd
import pytest

from delay_ews.reviews import baseline, evaluate
from delay_ews.reviews.classify import (
    BATCH,
    classify,
    cost_per_thousand,
    parse,
    prompt_version,
    saved_answers,
)
from delay_ews.reviews.data import LABELS
from delay_ews.reviews.llm import LimitReached, Reply


def reviews(count: int) -> pd.DataFrame:
    return pd.DataFrame({"review_id": [f"r{n}" for n in range(count)], "text": "não chegou"})


class PretendLLM:
    """Labels everything "late", and can give bad answers or refuse after some requests."""

    def __init__(self, bad_answers: int = 0, limit: int = 1000):
        self.bad_answers, self.limit, self.requests = bad_answers, limit, 0

    def __call__(self, instructions, message, schema) -> Reply:
        if self.requests == self.limit:
            raise LimitReached("429")
        self.requests += 1
        if self.requests <= self.bad_answers:
            return Reply("[]", 100, 10)
        answer = [{"n": item["n"], "label": "late"} for item in json.loads(message)]
        return Reply(json.dumps(answer), 100, 10)


@pytest.fixture
def files(tmp_path):
    return {"answers": tmp_path / "answers.csv", "calls": tmp_path / "calls.csv"}


@pytest.mark.parametrize(
    "text",
    [
        "not json",
        '[{"n": 1, "label": "late"}]',  # one review is missing
        '[{"n": 1, "label": "late"}, {"n": 1, "label": "late"}]',  # the same one twice
        '[{"n": 1, "label": "late"}, {"n": 3, "label": "late"}]',  # a review that was not sent
        '[{"n": 1, "label": "late"}, {"n": 2, "label": "angry"}]',  # an invented label
        '["late", "late"]',
        "{}",
    ],
)
def test_an_answer_that_breaks_the_rules_is_rejected(text):
    with pytest.raises(ValueError):
        parse(text, 2)


def test_labels_follow_the_numbers_not_the_order_of_the_answer():
    assert parse('[{"n": 2, "label": "late"}, {"n": 1, "label": "praise"}]', 2) == [
        "praise",
        "late",
    ]


def test_a_stopped_run_continues_without_asking_twice(files):
    table = reviews(BATCH * 3)
    with pytest.raises(SystemExit, match=f"{BATCH} reviews are left"):
        classify(table, PretendLLM(limit=2), **files)
    llm = PretendLLM()
    labels = classify(table, llm, **files)
    assert llm.requests == 1  # only the third batch
    assert list(labels.index) == list(table["review_id"]) and (labels == "late").all()


def test_an_edited_prompt_does_not_reuse_old_answers(files, monkeypatch, tmp_path):
    classify(reviews(2), PretendLLM(), **files)
    assert len(saved_answers(files["answers"])) == 2
    edited = tmp_path / "v1.txt"
    edited.write_text("new words")
    old = prompt_version()
    monkeypatch.setattr("delay_ews.reviews.classify.prompt_version", lambda: prompt_version(edited))
    assert prompt_version(edited) != old
    assert saved_answers(files["answers"]).empty


def test_rejected_answers_are_asked_again_and_counted_in_the_cost(files):
    classify(reviews(10), PretendLLM(bad_answers=1), **files)
    cost = cost_per_thousand(input_price=1, output_price=10, path=files["calls"])
    # Two requests for ten reviews: 200 tokens in and 20 out, so 20,000 and 2,000 per 1,000.
    assert cost == {"input_tokens": 20_000, "output_tokens": 2_000, "usd": 0.04}


def test_three_bad_answers_stop_the_run(files):
    with pytest.raises(SystemExit, match="break the rules"):
        classify(reviews(1), PretendLLM(bad_answers=3), **files)
    assert not files["answers"].exists()


def test_macro_f1_by_hand():
    actual = pd.Series(["late", "late", "praise", "praise"])
    predicted = pd.Series(["late", "praise", "praise", "praise"])
    result = evaluate.scores(actual, predicted)
    # late: precision 1, recall 1/2, F1 2/3. praise: precision 2/3, recall 1, F1 4/5.
    assert result["macro_f1"] == pytest.approx((2 / 3 + 4 / 5) / 2)
    assert result["accuracy"] == 0.75
    assert set(result["per_label"]) == {"late", "praise"}
    low, high = evaluate.macro_f1_range(actual, predicted, rounds=200)
    assert low <= result["macro_f1"] <= high


def test_a_perfect_classifier_has_no_range():
    labels = pd.Series(["late", "praise", "other"] * 5)
    assert evaluate.macro_f1_range(labels, labels, rounds=50) == [1.0, 1.0]


def test_the_llm_must_win_clearly():
    def result(simple, llm):
        return {"baseline": {"macro_f1": simple}, "llm": {"macro_f1": llm}}

    assert evaluate.choose(result(0.60, 0.70)) == "llm"
    assert evaluate.choose(result(0.60, 0.64)) == "baseline"


def test_the_simple_classifier_learns_from_words():
    late = [f"pedido {n} não chegou ainda" for n in range(10)]
    good = [f"produto {n} muito bom" for n in range(10)]
    texts, labels = pd.Series(late + good), pd.Series(["late"] * 10 + ["praise"] * 10)
    assert (baseline.predict_unseen(texts, labels) == labels).all()


def test_agreement_lists_what_changed():
    first = pd.DataFrame({"review_id": list("abcd"), "label": ["late", "late", "praise", "other"]})
    second = pd.DataFrame({"review_id": list("abc"), "label": ["late", "service", "praise"]})
    result = evaluate.agreement(first, second)
    assert result["reviews"] == 3 and result["same_label"] == pytest.approx(2 / 3)
    assert result["changes"] == {"late -> service": 1}


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    """Point every output at a temporary folder, with 280 invented labelled reviews."""
    words = dict(
        zip(LABELS, ["atrasou", "quebrou", "trocado", "feio", "sac", "bom", "x"], strict=True)
    )
    table = pd.DataFrame(
        [
            (f"{label}{n}", split, f"{words[label]} {n}", label, n % 5 == 0)
            for label in LABELS
            for n in range(20)
            for split in ("dev", "test")
        ],
        columns=["review_id", "split", "text", "label", "unsure"],
    )
    table["review_id"] += table["split"]
    for name in ("DEV", "TEST", "PREDICTIONS", "AGREEMENT", "SUMMARY"):
        monkeypatch.setattr(evaluate, name, tmp_path / getattr(evaluate, name).name)
    monkeypatch.setattr(evaluate, "WORK_DIR", tmp_path)
    monkeypatch.setattr(
        evaluate, "load_labelled", lambda split: table[table["split"] == split].copy()
    )
    monkeypatch.setattr(
        evaluate, "classify", lambda rows: pd.Series("late", index=rows["review_id"])
    )
    cost = {"input_tokens": 1, "output_tokens": 1, "usd": 0.001}
    monkeypatch.setattr(evaluate, "cost_per_thousand", lambda *prices: cost)
    return tmp_path


def test_the_locked_set_is_scored_once_and_published(workspace, capsys):
    with pytest.raises(SystemExit, match="review-dev"):
        evaluate.score_test()
    evaluate.score_dev()
    evaluate.score_test()
    result = json.loads(evaluate.TEST.read_text())
    assert result["chosen"] == "baseline"  # the pretend LLM only ever says "late"
    text = evaluate.SUMMARY.read_text()
    assert "**Used in the app: Simple classifier.**" in text and "Not measured yet" in text

    before = evaluate.TEST.read_text()
    evaluate.score_test()
    assert "already been scored" in capsys.readouterr().out
    assert evaluate.TEST.read_text() == before


def test_a_changed_prompt_must_be_scored_on_dev_before_the_locked_set(workspace, monkeypatch):
    evaluate.score_dev()
    monkeypatch.setattr(evaluate, "prompt_version", lambda: "v2-12345678")
    with pytest.raises(SystemExit, match="changed"):
        evaluate.score_test()


def test_published_scores_match_the_saved_answers():
    """Works the published figures out again from the files in Git. No key is needed."""
    if not evaluate.TEST.exists():
        pytest.skip("the locked set has not been scored yet")
    published = json.loads(evaluate.TEST.read_text())
    predictions = pd.read_csv(evaluate.PREDICTIONS)
    again = evaluate.compare(predictions)
    for name in evaluate.CLASSIFIERS:
        assert again[name]["macro_f1"] == pytest.approx(published[name]["macro_f1"])
        assert again[name]["accuracy"] == pytest.approx(published[name]["accuracy"])
    agreed = json.loads(evaluate.AGREEMENT.read_text()) if evaluate.AGREEMENT.exists() else None
    assert evaluate.SUMMARY.read_text() == evaluate.summary(published, predictions, agreed)
