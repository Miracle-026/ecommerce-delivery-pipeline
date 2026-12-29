# Version 2: what is done and what is left

Last updated: 29 December 2026, 22:10 UTC.

**Paste this whole file into a new Claude chat to continue.** It is written for a chat that cannot see the
repository. Never paste `.env` or an API key.

## What version 2 is

Phase 6 of the plan. It sorts Olist customer reviews (in Portuguese) into seven labels, compares a simple
text classifier with an LLM (Gemini) against labels given **by hand**, and shows complaint types by route
and seller in the app. It is finished when the scores on a locked test set are published, with the cost per
1,000 reviews, and v2.0 is tagged.

The labels: `late`, `damaged`, `wrong_item`, `not_as_described`, `service`, `praise`, `other`.

## State

| Piece | State |
| --- | --- |
| Labelling guidelines, 400 chosen reviews, labelling page | Done, [PR #65](https://github.com/Miracle-026/ecommerce-delivery-pipeline/pull/65), not merged |
| Simple classifier, Gemini classifier, scoring | Being built, issue #63 |
| Complaints page in the app | Not started, issue #64 |
| Your labels | Not started. Only you can do this |

## Do this first

1. **Download `label_reviews.html`** from the project thread to your laptop, and keep a copy. It holds the
   English translations, and it is **not on GitHub**, because the repository is public and the rule is to
   commit no Olist data. Without it, `make label-page` still builds the page, in Portuguese only.
2. **Open it in Chrome** and label at least 300 of the 400 reviews with keys 1 to 7. Read
   [LABELLING.md](LABELLING.md) first, which takes five minutes. Download the CSV now and then as a backup.
3. **Create a free Gemini key** at https://aistudio.google.com/apikey and add this line to `.env`:
   `GEMINI_API_KEY=your-key`

## Rules that must not be broken

- The labels are the author's own. No AI suggests or fills in a label.
- The locked half is scored **once**, after the prompt is final. Never change the prompt because of it.
- Git holds review ids and labels, never review text. Never commit anything in `data/`, or `.env`.
- Never invent a score. If the simple classifier wins, use it and say so.
- Ask before anything writes to Neon.
