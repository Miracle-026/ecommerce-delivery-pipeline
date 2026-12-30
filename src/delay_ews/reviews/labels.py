"""Read the hand labels, and refuse a file with mistakes in it.

Check your download with: make review-check
"""

import pandas as pd

from delay_ews.reviews.data import LABELS, LABELS_DIR, load_reviews
from delay_ews.reviews.sample import SAMPLE

FIRST_ROUND = LABELS_DIR / "review_labels.csv"
SECOND_ROUND = LABELS_DIR / "review_labels_second.csv"
ENOUGH = 300  # the PRD asks for 300 to 500


def check_labels(labels: pd.DataFrame, sample: pd.DataFrame) -> pd.DataFrame:
    """Return the labels with their split. Raise an error that says what is wrong."""
    missing = {"review_id", "label", "unsure"} - set(labels.columns)
    if missing:
        raise ValueError(f"The labels file has no column {sorted(missing)}")
    if labels["review_id"].duplicated().any():
        raise ValueError("The labels file has the same review twice")
    wrong = set(labels["label"]) - set(LABELS)
    if wrong:
        raise ValueError(f"Unknown labels: {sorted(map(str, wrong))}. Use only {LABELS}")
    if not labels["review_id"].isin(sample["review_id"]).all():
        raise ValueError("The labels file has reviews that are not in the sample")
    return sample.merge(labels, on="review_id", validate="one_to_one")


def load_labelled(split: str | None = None) -> pd.DataFrame:
    """The labelled reviews with their text, for "dev", "test" or both."""
    if not FIRST_ROUND.exists():
        raise SystemExit(f"No labels yet. Save the page's CSV as {FIRST_ROUND}")
    labelled = check_labels(pd.read_csv(FIRST_ROUND), pd.read_csv(SAMPLE))
    if len(labelled) < ENOUGH:
        raise SystemExit(f"Only {len(labelled)} reviews are labelled. Label at least {ENOUGH}.")
    labelled = labelled.merge(load_reviews(), on="review_id", validate="one_to_one")
    return labelled if split is None else labelled[labelled["split"] == split]


def main() -> None:
    labelled = load_labelled()
    # Counts only, for both halves together, so this says nothing about the locked set alone.
    print(labelled["label"].value_counts().reindex(LABELS, fill_value=0).to_string())
    print(f"\n{len(labelled)} labels are ready. {labelled['unsure'].sum()} are marked not sure.")


if __name__ == "__main__":
    main()
