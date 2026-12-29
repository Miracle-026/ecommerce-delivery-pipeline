"""Score both classifiers against the hand labels.

dev:       score the development half. Repeat as often as you like while changing the prompt.
test:      score the locked half. It runs once, after the prompt is final.
agreement: compare your two rounds of labels.
"""

import argparse
import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score, confusion_matrix, precision_recall_fscore_support

from delay_ews.reviews import baseline
from delay_ews.reviews.classify import classify, cost_per_thousand, prompt_version
from delay_ews.reviews.data import LABEL_NAMES, LABELS, ROOT, WORK_DIR
from delay_ews.reviews.labels import FIRST_ROUND, SECOND_ROUND, load_labelled
from delay_ews.reviews.llm import INPUT_PRICE, MODEL, OUTPUT_PRICE

REPORTS_DIR = ROOT / "reports"
DEV, TEST = REPORTS_DIR / "review_dev.json", REPORTS_DIR / "review_test.json"
PREDICTIONS = REPORTS_DIR / "review_test_predictions.csv"
AGREEMENT = REPORTS_DIR / "review_agreement.json"
SUMMARY = REPORTS_DIR / "REVIEW_RESULTS.md"
# Fixed before any label existed. The LLM needs a key, a provider and tokens, so it must win
# clearly. The choice is made on the development half; the locked half only reports.
MARGIN = 0.05
CLASSIFIERS = {"baseline": "Simple classifier", "llm": "LLM"}


def scores(actual: pd.Series, predicted: pd.Series) -> dict:
    """Macro-F1, accuracy and precision, recall and F1 per label.

    Macro-F1 is the plain average of the labels' F1, so a rare complaint counts as much as
    praise. A label that nobody gave by hand in this half is left out of the average.
    """
    used = [label for label in LABELS if (actual == label).any()]
    columns = precision_recall_fscore_support(
        actual, predicted, labels=used, average=None, zero_division=0
    )
    per_label = pd.DataFrame(
        dict(zip(["precision", "recall", "f1", "reviews"], columns, strict=True)), index=used
    )
    return {
        "macro_f1": float(per_label["f1"].mean()),
        "accuracy": float((actual == predicted).mean()),
        "per_label": per_label.astype({"reviews": int}).to_dict("index"),
    }


def macro_f1_range(actual: pd.Series, predicted: pd.Series, rounds: int = 1000) -> list[float]:
    """A 95% range for macro-F1, from drawing the reviews again and again with repeats."""
    pick = np.random.default_rng(2018)
    actual, predicted = np.asarray(actual), np.asarray(predicted)
    results = []
    for _ in range(rounds):
        rows = pick.integers(0, len(actual), len(actual))
        table = pd.crosstab(actual[rows], predicted[rows]).reindex(columns=LABELS, fill_value=0)
        right = np.array([table.at[label, label] for label in table.index])
        # F1 = 2 x right / (given by hand + given by the classifier)
        given = table.sum(axis=1).to_numpy() + table.sum()[table.index].to_numpy()
        results.append((2 * right / given).mean())
    return [float(value) for value in np.quantile(results, [0.025, 0.975])]


def compare(table: pd.DataFrame) -> dict:
    """Score every classifier. table has the columns label, unsure, baseline and llm."""
    result = {}
    for name in CLASSIFIERS:
        result[name] = scores(table["label"], table[name])
        result[name]["macro_f1_range"] = macro_f1_range(table["label"], table[name])
        sure = table[~table["unsure"]]
        result[name]["accuracy_when_sure"] = float((sure["label"] == sure[name]).mean())
    return result


def choose(result: dict) -> str:
    gain = result["llm"]["macro_f1"] - result["baseline"]["macro_f1"]
    return "llm" if gain >= MARGIN else "baseline"


def show(result: dict, reviews: int) -> None:
    print(f"\n{reviews} reviews")
    for name, title in CLASSIFIERS.items():
        low, high = result[name]["macro_f1_range"]
        print(
            f"\n{title}: macro-F1 {result[name]['macro_f1']:.3f} (95% range {low:.3f}-{high:.3f})"
        )
        table = pd.DataFrame(result[name]["per_label"]).T
        print(table.round(2).astype({"reviews": int}).to_string())


def score_dev() -> None:
    table = load_labelled("dev")
    table["baseline"] = baseline.predict_unseen(table["text"], table["label"])
    table["llm"] = classify(table).to_numpy()
    result = compare(table)
    show(result, len(table))
    result |= {"model": MODEL, "prompt": prompt_version(), "reviews": len(table)}
    result["chosen"] = choose(result)
    _save(DEV, result)

    # Review text, so this stays out of Git.
    errors = WORK_DIR / "review_errors_dev.csv"
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    wrong = table[(table["label"] != table["llm"]) | (table["label"] != table["baseline"])]
    wrong[["review_id", "text", "label", "unsure", "llm", "baseline"]].to_csv(errors, index=False)
    print(f"\nChosen by the rule (LLM must win by {MARGIN}): {CLASSIFIERS[result['chosen']]}")
    print(f"Read the mistakes in {errors}")


def score_test() -> None:
    if TEST.exists():
        print(f"The locked set has already been scored. See {TEST}")
        return
    if not DEV.exists():
        raise SystemExit("Run `make review-dev` first: the choice is made there.")
    dev = json.loads(DEV.read_text())
    if dev["prompt"] != prompt_version() or dev["model"] != MODEL:
        raise SystemExit("The prompt or model changed since `make review-dev`. Run that again.")
    train, table = load_labelled("dev"), load_labelled("test")
    table["baseline"] = baseline.build().fit(train["text"], train["label"]).predict(table["text"])
    table["llm"] = classify(table).to_numpy()
    result = compare(table)
    show(result, len(table))
    result |= {
        "run_on": str(date.today()),
        "model": MODEL,
        "prompt": prompt_version(),
        "reviews": len(table),
        "trained_on": len(train),
        "chosen": dev["chosen"],
        "per_1000_reviews": cost_per_thousand(INPUT_PRICE, OUTPUT_PRICE),
    }
    # The predictions let CI repeat the scores without a key.
    columns = ["review_id", "label", "unsure", "baseline", "llm"]
    table[columns].to_csv(PREDICTIONS, index=False)
    _save(TEST, result)
    write_summary()


def agreement(first: pd.DataFrame, second: pd.DataFrame) -> dict:
    """How often the same person gave the same label twice."""
    both = first.merge(second, on="review_id", suffixes=("_first", "_second"))
    one, two = both["label_first"], both["label_second"]
    changed = both[one != two]
    pairs = changed["label_first"] + " -> " + changed["label_second"]
    return {
        "reviews": len(both),
        "same_label": float((one == two).mean()),
        # 0 means no better than chance, 1 means always the same.
        "kappa": float(cohen_kappa_score(one, two)),
        "changes": {pair: int(count) for pair, count in pairs.value_counts().items()},
    }


def score_agreement() -> None:
    if not SECOND_ROUND.exists():
        raise SystemExit(f"Save the CSV of the second round as {SECOND_ROUND}")
    result = agreement(pd.read_csv(FIRST_ROUND), pd.read_csv(SECOND_ROUND))
    _save(AGREEMENT, result)
    print(json.dumps(result, indent=2))
    if TEST.exists():
        write_summary()


def _save(path: Path, result: dict) -> None:
    path.write_text(json.dumps(result, indent=2) + "\n")


def _rows(header: list[str], rows: list[list]) -> str:
    lines = [header, ["---"] * len(header), *rows]
    return "\n".join("| " + " | ".join(map(str, line)) + " |" for line in lines)


def summary(result: dict, predictions: pd.DataFrame, agreed: dict | None) -> str:
    """The published results as Markdown. Every number comes from the saved files."""
    best = result["chosen"]
    used = list(result[best]["per_label"])
    counts = confusion_matrix(predictions["label"], predictions[best], labels=LABELS)
    confusion = pd.DataFrame(counts, index=LABELS, columns=LABELS)
    mistakes = confusion.stack()
    mistakes = mistakes[[a != b for a, b in mistakes.index]].sort_values(ascending=False)
    cost = result["per_1000_reviews"]
    ranges = {n: "{:.2f} to {:.2f}".format(*result[n]["macro_f1_range"]) for n in CLASSIFIERS}
    if agreed:
        own = (
            f"The author labelled {agreed['reviews']} reviews again a week later and gave the same "
            f"label {agreed['same_label']:.0%} of the time (kappa {agreed['kappa']:.2f}). No "
            "classifier can be expected to agree with the labels more than that."
        )
    else:
        own = "Not measured yet. 50 reviews are labelled again a week after the first round."
    return f"""# Review classification: results

Written by `make review-test`. Do not edit it by hand.

Scored once, on {result["run_on"]}, on {
        result["reviews"]
    } locked reviews that were never used to train
the simple classifier or change the prompt. The simple classifier learned from {
        result["trained_on"]
    }
other reviews.

{
        _rows(
            ["", *CLASSIFIERS.values()],
            [
                ["**Macro-F1**", *(f"**{result[n]['macro_f1']:.2f}**" for n in CLASSIFIERS)],
                ["95% range", *ranges.values()],
                ["Accuracy", *(f"{result[n]['accuracy']:.0%}" for n in CLASSIFIERS)],
                [
                    "Accuracy where the author was sure",
                    *(f"{result[n]['accuracy_when_sure']:.0%}" for n in CLASSIFIERS),
                ],
                ["Cost per 1,000 reviews", "0", f"${cost['usd']:.3f} (free on the free tier)"],
            ],
        )
    }

**Used in the app: {
        CLASSIFIERS[best]
    }.** The rule was fixed before labelling: the LLM is used only if its
macro-F1 on the development set is at least {MARGIN} higher.

The LLM is `{result["model"]}` with prompt `{result["prompt"]}`. It used {
        cost["input_tokens"]:,} input and
{cost["output_tokens"]:,} output tokens per 1,000 reviews. The cost uses paid prices of ${
        INPUT_PRICE:.2f}
and ${OUTPUT_PRICE:.2f} per million tokens.

## By label ({CLASSIFIERS[best]})

{
        _rows(
            ["Label", "Precision", "Recall", "F1", "Reviews"],
            [
                [
                    LABEL_NAMES[label],
                    *(
                        f"{result[best]['per_label'][label][m]:.2f}"
                        for m in ("precision", "recall")
                    ),
                    f"{result[best]['per_label'][label]['f1']:.2f}",
                    result[best]["per_label"][label]["reviews"],
                ]
                for label in used
            ],
        )
    }

A label with few reviews has an uncertain score.

## Most common mistakes ({CLASSIFIERS[best]})

{
        _rows(
            ["Label by hand", "Label by the classifier", "Reviews"],
            [
                [LABEL_NAMES[a], LABEL_NAMES[b], n]
                for (a, b), n in mistakes[mistakes > 0].head(5).items()
            ],
        )
    }

## How clear are the labels?

{own}

## Limits

- One person labelled everything, with English machine translations beside the Portuguese.
- Low ratings were drawn more often than they occur, so these scores describe this mix of reviews.
- Claude translated the sample and then wrote the first prompt, so its author had seen the locked
  reviews. No labels existed at that time.
"""


def write_summary() -> None:
    agreed = json.loads(AGREEMENT.read_text()) if AGREEMENT.exists() else None
    text = summary(json.loads(TEST.read_text()), pd.read_csv(PREDICTIONS), agreed)
    SUMMARY.write_text(text, encoding="utf-8")
    print(f"\nWrote {SUMMARY}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    steps = {"dev": score_dev, "test": score_test, "agreement": score_agreement}
    parser.add_argument("step", choices=steps)
    steps[parser.parse_args().step]()
