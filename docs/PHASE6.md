# Version 2: what is done and what is left

Last updated: 30 December 2026, 14:35 UTC.

**To continue, paste this whole file into a new Claude chat and say which step you are on.** It is written
for a chat that cannot see the repository, so also paste the file or error you are asking about. Never
paste `.env` or an API key.

## What version 2 is

Phase 6 of the plan. It sorts Olist customer reviews (in Portuguese) by topic. It compares a simple text
classifier with an LLM (Gemini) against labels given **by hand**, then shows complaint types by route and
seller in the app. It is finished when the scores on a locked test set are published with the cost per
1,000 reviews, and v2.0 is tagged.

| Label | Meaning |
| --- | --- |
| `late` | The whole order is late, never came, or was sold without stock |
| `damaged` | Broken, scratched, dirty or used, or does not work |
| `wrong_item` | Different product, colour, size or model, or part of the order missing |
| `not_as_described` | The right item, but worse than or unlike the advert, or not genuine |
| `service` | No reply, refund, return, cancellation, invoice, shipping price, collection |
| `praise` | Happy or simply fine, with no real complaint |
| `other` | Neutral, unclear, or a complaint that fits nothing above |

## State

| Piece | State |
| --- | --- |
| Guidelines, 400 chosen reviews, labelling page | Built, [PR #65](https://github.com/Miracle-026/ecommerce-delivery-pipeline/pull/65), merged |
| Simple classifier, Gemini classifier, scoring | Built, [PR #66](https://github.com/Miracle-026/ecommerce-delivery-pipeline/pull/66), **not merged** |
| Complaints page, and one command for the rest | Built, [PR #67](https://github.com/Miracle-026/ecommerce-delivery-pipeline/pull/67), **not merged** |
| Your labels | Not started. Only you can do this |
| Scores, sorted reviews, README, v2.0 | Not started. They need the labels |

The whole path was rehearsed with pretend labels and a pretend Gemini. **No review has been sent to the real
Gemini yet**, so the first real run is the first real test of that part.

## What to do, in order

### 1. Save the labelling page (2 minutes, do it first)
Download `label_reviews.html` from the project thread to your laptop. It holds the English translations
and is **not on GitHub**, because the repository is public and the rule is to commit no Olist data. If it is
lost, `make label-page` builds it again, in Portuguese only.

### 2. Merge the pull requests
#65 is merged. Merge #66, then #67. For each one:

1. Check that it says "into `main`". #66 and #67 change to `main` by themselves once the branch before them
   is **deleted**, so press **Delete branch** after every merge. If one does not change, press **Edit** beside
   its title and choose `main`.
2. If it says the branch is out of date, press **Update branch**.
3. Wait for the `test` check, about three minutes, then **Squash and merge**.

Only #67 changes the daily job: from its next run, dbt also builds two tables in Neon, about 10 MB together.
Visitors see no change, because the Complaints page stays hidden until step 7.

### 3. Label at least 300 reviews
1. Read [LABELLING.md](LABELLING.md). If you disagree with a rule, change it before you start.
2. Open `label_reviews.html` in Chrome on the laptop. Press 1 to 7 for a label, U for not sure, and the left
   arrow to go back. It saves as you go. All 400 is better, and 300 is enough.
3. Press **Download labels (CSV)**, now and then as a backup and again at the end.
4. Copy the file into the repository and check it:

```bash
git switch main && git pull && uv sync
git switch -c feat/review-results
cp /mnt/c/Users/YOUR-WINDOWS-NAME/Downloads/review_labels.csv labels/review_labels.csv
make review-check
git add labels/review_labels.csv && git commit -m "feat: add hand labels"
```

You should see a count for each label and "labels are ready". First open an issue called "Publish the review
classification results", so that the pull request has something to close.

### 4. Get a free Gemini key
Create it at https://aistudio.google.com/apikey and add one line to `.env`: `GEMINI_API_KEY=your-key`.
On the free tier Google may use what you send. That is fine here, because the reviews are public.

### 5. Score the development half, and improve the prompt if you want
```bash
make review-dev
```
It prints macro-F1 and a table per label for both classifiers. The mistakes are in
`data/processed/review_errors_dev.csv`.

To improve the prompt, copy `src/delay_ews/reviews/prompts/v1.txt` to `v2.txt`, edit `v2.txt`, change the
`PROMPT` line in `src/delay_ews/reviews/classify.py` to `v2.txt`, and run `make review-dev` again. Two or three
rounds are plenty. Do not copy reviews into the prompt.

### 6. Score the locked half once, then sort all low-rated reviews
```bash
make reviews
```
This checks the labels, scores both halves and sorts 14,265 reviews. If Gemini wins, that is about 570
requests, which may be more than one day's free limit. If it stops, **run the same command again the next
day**. Nothing is lost or asked twice.

It writes `reports/REVIEW_RESULTS.md` (the scores to publish) and `dbt/seeds/review_labels.csv` (the topics).

### 7. Look at it, then publish
```bash
make db-up transform app      # the Complaints page now appears, on your local data
make format lint test test-integration
git add labels reports dbt/seeds src
git status                    # nothing from data/, and no .env
git commit -m "feat: publish the review classification results"
git push -u origin feat/review-results
```
Check that `DATABASE_URL` in `.env` points to `localhost` before `make transform`. Before the pull request,
add a short section to `README.md` with the macro-F1 of both classifiers, the cost per 1,000 reviews and a
link to `reports/REVIEW_RESULTS.md`. Copy the numbers from that file.

After merging, the page appears in the live app at once, and it fills after the next daily run.

### 8. A week after step 3, label 50 again
Open the same page and press **Second round (50)**. Do not look at your first labels. Save the file as
`labels/review_labels_second.csv`, run `make review-agreement`, and commit both changed reports.

### 9. Tag v2.0
Change `version` in `pyproject.toml` to `2.0.0`, run `uv lock`, and merge that. Then publish a release with the
tag `v2.0`, as you did for v1.0.

## If something goes wrong

| Message | What to do |
| --- | --- |
| `No labels yet` | The file is not at `labels/review_labels.csv` |
| `Unknown labels` or `twice` | The CSV was edited. Download it from the page again |
| `Gemini refused the request (400)` or `(403)` | The key is wrong, or not in `.env` |
| `Gemini refused the request (404)` | The model was retired. Put a current Flash-Lite model in `MODEL`, and its prices, in `src/delay_ews/reviews/llm.py`, then run `make review-dev` again |
| `Gemini is not accepting more requests` | The free limit. Run the same command again later |
| `The prompt or model changed` | Run `make review-dev`, then `make review-test` |

## Files

| File | What it does |
| --- | --- |
| `docs/LABELLING.md` | The labelling rules |
| `labels/review_sample.csv` | The 400 chosen review ids, and which half each is in |
| `src/delay_ews/reviews/data.py` | The label list, file locations and loading of reviews |
| `.../sample.py`, `label_page.py`, `label_page.html` | Choose the sample and build the page |
| `.../labels.py` | Checks your CSV |
| `.../baseline.py` | The simple classifier: word and letter groups with logistic regression |
| `.../llm.py` | The only file that talks to Gemini |
| `.../classify.py`, `prompts/v1.txt` | Sends 25 reviews at a time, checks and saves each answer |
| `.../evaluate.py` | Scores both classifiers and writes the results page |
| `.../topics.py` | Sorts all low-rated reviews with the chosen classifier |
| `dbt/models/marts/fct_reviews.sql` | One row per review and order, with its topic |
| `app/complaints.py` | The Complaints page |

## Rules that must not be broken

- The labels are the author's own. No AI suggests or fills in a label.
- The locked half is scored **once**. Never change the prompt because of it, and never delete
  `reports/review_test.json` to run it again.
- The LLM is used only if its macro-F1 on the development half is at least 0.05 higher. This was fixed before
  labelling. If the simple classifier wins, use it and say so.
- Git holds review ids and labels, never review text. Never commit anything in `data/`, or `.env`.
- Never invent a score. Every published number comes from `reports/`.
- Ask before anything writes to Neon.

## Be ready to answer

1. **How do you know the LLM is good enough?** It was compared with a simple classifier on reviews that neither
   was tuned on, with a rule fixed in advance and a range for each score.
2. **What did you do with ambiguous reviews?** Wrote rules first, gave each review one main label, marked the
   unsure ones and scored them separately, and labelled 50 again to measure agreement.
3. **Why macro-F1?** It counts a rare complaint as much as praise.
4. **What is the weakest point?** One person labelled, using machine translations. The assistant that wrote the
   first prompt had also read the sample while translating it, before any label existed.
