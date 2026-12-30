"""Build the labelling page: one HTML file that works offline and saves in the browser.

Run it with: make label-page. The page holds review text, so it stays in data/, out of Git.
"""

import json
from pathlib import Path

import pandas as pd

from delay_ews.reviews.data import LABEL_NAMES, LABELS, WORK_DIR, load_reviews
from delay_ews.reviews.sample import SAMPLE

TEMPLATE = Path(__file__).with_name("label_page.html")
TRANSLATIONS = WORK_DIR / "review_translations.csv"  # review_id, english
PAGE = WORK_DIR / "label_reviews.html"

# Short forms of the definitions in docs/LABELLING.md.
HINTS = {
    "late": "Whole order late, never came, or sold without stock",
    "damaged": "Broken, scratched, dirty, used, or does not work",
    "wrong_item": "Different product, colour, size or model, or part of the order missing",
    "not_as_described": "Right item, but worse than or unlike the advert, or not genuine",
    "service": "No reply, refund, return, cancellation, invoice, shipping price, collection",
    "praise": "Happy or simply fine, including “ok” and “arrived early”",
    "other": "Neutral, unclear, or a complaint that fits nothing above",
}


def build_page(sample: pd.DataFrame, reviews: pd.DataFrame, english: dict[str, str]) -> str:
    """Put the sampled reviews into the template. The page never shows the star rating."""
    text = reviews.set_index("review_id")["text"]
    rows = [
        {
            "id": row.review_id,
            "pt": text[row.review_id],
            "en": english.get(row.review_id, ""),
            "again": bool(row.second_round),
        }
        for row in sample.itertuples()
    ]
    labels = [{"id": name, "name": LABEL_NAMES[name], "hint": HINTS[name]} for name in LABELS]

    def embed(value) -> str:
        # "<" is escaped so that no review can close the script tag.
        return json.dumps(value, ensure_ascii=False).replace("<", "\\u003c")

    page = TEMPLATE.read_text(encoding="utf-8")
    return page.replace("__LABELS__", embed(labels)).replace("__REVIEWS__", embed(rows))


def main() -> None:
    english = {}
    if TRANSLATIONS.exists():
        english = pd.read_csv(TRANSLATIONS).set_index("review_id")["english"].to_dict()
    page = build_page(pd.read_csv(SAMPLE), load_reviews(), english)
    WORK_DIR.mkdir(parents=True, exist_ok=True)
    PAGE.write_text(page, encoding="utf-8")
    print(f"Open {PAGE} in a browser. {len(english)} reviews have an English translation.")


if __name__ == "__main__":
    main()
