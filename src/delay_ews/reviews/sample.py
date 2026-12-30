"""Choose the reviews to label by hand, and lock half of them away as the test set.

Run once with: make review-sample. The result is in Git, so the choice cannot drift.
"""

import pandas as pd

from delay_ews.reviews.data import LABELS_DIR, load_reviews, plain

SAMPLE = LABELS_DIR / "review_sample.csv"
SEED = 2018
# Reviews per star rating in each block of 20. Complaints are what the project is about, and
# a plain random sample would be over half praise, so low ratings are drawn more often.
PER_BLOCK = {1: 7, 2: 4, 3: 3, 4: 2, 5: 4}
BLOCKS = 20  # 20 x 20 = 400 reviews
SECOND_ROUND = 50


def choose(reviews: pd.DataFrame, blocks: int = BLOCKS) -> pd.DataFrame:
    """Return the sample in labelling order: position, review_id, split, second_round.

    Every block has the same mix of ratings and the same split, so stopping after any block
    (for example at 300) still leaves a balanced set.
    """
    # The same short text twice would put one review in both halves.
    unique = reviews.loc[~reviews["text"].map(plain).duplicated()]
    parts = []
    for stars, count in PER_BLOCK.items():
        drawn = unique[unique["stars"] == stars].sample(count * blocks, random_state=SEED)
        parts.append(drawn.assign(block=[i // count for i in range(len(drawn))]))
    # Shuffle inside each block, so neither the rating nor the split can be guessed.
    sample = pd.concat(parts).sample(frac=1, random_state=SEED).sort_values("block", kind="stable")
    sample = sample.reset_index(drop=True)
    # Within one block and rating, alternate the two halves. Odd counts swap between blocks.
    turn = sample.groupby(["block", "stars"]).cumcount() + sample["block"]
    sample["split"] = turn.mod(2).map({0: "dev", 1: "test"})
    # The second round comes from the first 300, which are the ones sure to be labelled.
    again = sample.head(300).sample(min(SECOND_ROUND, len(sample)), random_state=SEED).index
    sample["second_round"] = sample.index.isin(again)
    sample["position"] = sample.index + 1
    return sample[["position", "review_id", "split", "second_round"]]


def main() -> None:
    if SAMPLE.exists():
        raise SystemExit(f"{SAMPLE} already exists. A new sample would throw away your labels.")
    sample = choose(load_reviews())
    LABELS_DIR.mkdir(exist_ok=True)
    sample.to_csv(SAMPLE, index=False)
    print(f"Chose {len(sample)} reviews: {sample['split'].value_counts().to_dict()}")


if __name__ == "__main__":
    main()
