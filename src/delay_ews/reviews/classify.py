"""Label reviews with the LLM, and never pay for the same answer twice.

Answers are saved after every request, so a stopped run continues where it was.
"""

import csv
import hashlib
import json
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from delay_ews.reviews.data import LABELS, LABELS_DIR
from delay_ews.reviews.llm import MODEL, LimitReached, Reply, ask_gemini

PROMPT = Path(__file__).parent / "prompts" / "v1.txt"
ANSWERS = LABELS_DIR / "llm_answers.csv"  # one row per review, model and prompt
CALLS = LABELS_DIR / "llm_calls.csv"  # one row per request, with its tokens
BATCH = 25  # reviews in one request: fewer requests, so a free daily limit goes further
TRIES = 3  # for an answer that does not fit the rules

SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "n": {"type": "integer"},
            "label": {"type": "string", "enum": list(LABELS)},
        },
        "required": ["n", "label"],
    },
}


def prompt_version(path: Path = PROMPT) -> str:
    """The file's name and a fingerprint of its text. Any edit makes a new version, so an
    answer to an old prompt is never mistaken for an answer to the new one."""
    return f"{path.stem}-{hashlib.sha256(path.read_bytes()).hexdigest()[:8]}"


def parse(text: str, count: int) -> list[str]:
    """Return the labels in order. Raise ValueError unless every review has one valid label."""
    items = json.loads(text)  # JSONDecodeError is a ValueError too
    try:
        labels = {item["n"]: item["label"] for item in items}
    except (KeyError, TypeError) as error:
        raise ValueError(f"wrong shape: {error!r}") from None
    if len(items) != count or set(labels) != set(range(1, count + 1)):
        raise ValueError(f"expected reviews 1 to {count}, got {len(items)} answers")
    if not set(labels.values()) <= set(LABELS):
        raise ValueError("a label that is not in the list")
    return [labels[n] for n in range(1, count + 1)]


def saved_answers(path: Path = ANSWERS) -> pd.Series:
    """Labels already given by this model and this version of the prompt, by review_id."""
    if not path.exists():
        return pd.Series(dtype=str, name="label")
    table = pd.read_csv(path)
    current = (table["model"] == MODEL) & (table["prompt"] == prompt_version())
    return table[current].set_index("review_id")["label"]


def _append(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with path.open("a", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        if is_new:
            writer.writeheader()
        writer.writerows(rows)


def _label_batch(texts: list[str], ask: Callable[..., Reply], calls: Path) -> list[str]:
    message = json.dumps(
        [{"n": n, "text": text} for n, text in enumerate(texts, start=1)], ensure_ascii=False
    )
    for attempt in range(1, TRIES + 1):
        started = time.monotonic()
        reply = ask(PROMPT.read_text(encoding="utf-8"), message, SCHEMA)
        try:
            labels, problem = parse(reply.text, len(texts)), ""
        except ValueError as error:
            labels, problem = None, str(error)
        # A rejected answer is logged too: its tokens count towards the cost.
        row = {
            "called_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "model": MODEL,
            "prompt": prompt_version(),
            "reviews": len(texts),
            "accepted": labels is not None,
            "input_tokens": reply.input_tokens,
            "output_tokens": reply.output_tokens,
            "seconds": round(time.monotonic() - started, 1),
        }
        _append(calls, [row])
        if labels is not None:
            return labels
        print(f"  answer rejected, try {attempt} of {TRIES}: {problem}")
    raise SystemExit("The LLM gave three answers in a row that break the rules. Stopping.")


def classify(
    reviews: pd.DataFrame,
    ask: Callable[..., Reply] = ask_gemini,
    answers: Path = ANSWERS,
    calls: Path = CALLS,
) -> pd.Series:
    """Return a label for every review (review_id, text), asking only for the missing ones."""
    done = saved_answers(answers)
    todo = reviews[~reviews["review_id"].isin(done.index)]
    for start in range(0, len(todo), BATCH):
        batch = todo.iloc[start : start + BATCH]
        try:
            labels = _label_batch(list(batch["text"]), ask, calls)
        except LimitReached as error:
            left = len(todo) - start
            raise SystemExit(
                f"Gemini is not accepting more requests ({error}).\n{left} reviews are left. "
                "Everything so far is saved. If this is the daily limit, it resets at midnight "
                "Pacific time. Run the same command again then."
            ) from None
        _append(
            answers,
            [
                {"review_id": review, "model": MODEL, "prompt": prompt_version(), "label": label}
                for review, label in zip(batch["review_id"], labels, strict=True)
            ],
        )
        print(f"  {start + len(batch)} of {len(todo)} reviews labelled")
    return saved_answers(answers).reindex(reviews["review_id"])


def cost_per_thousand(input_price: float, output_price: float, path: Path = CALLS) -> dict:
    """Average tokens for 1,000 reviews, and what they would cost on the paid tier."""
    calls = pd.read_csv(path)
    calls = calls[(calls["model"] == MODEL) & (calls["prompt"] == prompt_version())]
    reviews = calls.loc[calls["accepted"], "reviews"].sum()  # retries cost, but add no review
    tokens_in = calls["input_tokens"].sum() / reviews * 1000
    tokens_out = calls["output_tokens"].sum() / reviews * 1000
    return {
        "input_tokens": round(tokens_in),
        "output_tokens": round(tokens_out),
        "usd": round((tokens_in * input_price + tokens_out * output_price) / 1e6, 4),
    }
