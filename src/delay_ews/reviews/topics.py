"""Sort every low-rated review with the chosen classifier, for the app's Complaints page.

Run it with: make review-topics. The result is a dbt seed, a small CSV in Git that dbt loads as a
table. The daily job never calls an LLM.
"""

import json

import pandas as pd

from delay_ews.reviews import baseline, evaluate
from delay_ews.reviews.classify import classify
from delay_ews.reviews.data import LABELS, ROOT, load_reviews
from delay_ews.reviews.labels import load_labelled

SEED = ROOT / "dbt" / "seeds" / "review_labels.csv"
LOW_STARS = 3  # 1 to 3 stars. Happier reviews are nearly all praise and would double the cost


def has_topics() -> bool:
    """The seed starts with a header only. The app shows the page once it has rows."""
    with SEED.open(encoding="utf-8") as file:
        return sum(1 for _ in file) > 1


def main() -> None:
    if not evaluate.TEST.exists():
        raise SystemExit(
            "Run `make review-test` first: its result decides which classifier to use."
        )
    chosen = json.loads(evaluate.TEST.read_text())["chosen"]
    reviews = load_reviews()
    reviews = reviews[reviews["stars"] <= LOW_STARS]
    print(f"Sorting {len(reviews):,} reviews with the {evaluate.CLASSIFIERS[chosen].lower()}")
    if chosen == "llm":
        topics = classify(reviews).to_numpy()
    else:
        # The same model that was scored: trained on the development half only.
        train = load_labelled("dev")
        topics = baseline.build().fit(train["text"], train["label"]).predict(reviews["text"])
    table = pd.DataFrame({"review_id": reviews["review_id"], "topic": topics})
    # Sorted, so that Git shows only the reviews whose label changed.
    table.sort_values("review_id").to_csv(SEED, index=False, lineterminator="\n")
    print(table["topic"].value_counts().reindex(LABELS, fill_value=0).to_string())
    print(f"\nWrote {SEED}. Build it locally with `make transform`, then commit it.")


if __name__ == "__main__":
    main()
