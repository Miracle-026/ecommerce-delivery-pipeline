.PHONY: lint format test test-integration db-up db-down download tables load replay transform score daily app freshness \
	history backtest calibrate train final-test charts demo demo-down

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

test:
	uv run pytest -m "not integration"

test-integration:
	uv run pytest -m integration

db-up:
	docker compose up -d --wait

db-down:
	docker compose down

# Everything in Docker, with no Python needed: load, build, score, then open the app at
# http://localhost:8501. Press Ctrl+C to stop it. It uses the same local database as db-up.
demo:
	docker compose --profile demo up --build

# Remove the demo's containers. The data stays for next time.
demo-down:
	docker compose --profile demo down

download:
	uv run python -m delay_ews.ingest.download

tables:
	uv run python -m delay_ews.schema

# First load: everything known at the end of 31 May 2018.
load: download tables
	uv run python -m delay_ews.ingest.replay --as-of 2018-05-31

# Move the simulated clock forward: make replay, or make replay DAYS=7
DAYS ?= 1
replay:
	uv run python -m delay_ews.ingest.replay --days $(DAYS)

# Build every dbt model, then test it. Run it after load or replay.
transform:
	uv run python -m delay_ews.warehouse build

# Give every new order one risk score. Run it after transform.
score:
	uv run python -m delay_ews.model.score

# Everything the scheduled job does, on the database in DATABASE_URL: make daily DAYS=7
daily: tables replay transform score

# Open the app at http://localhost:8501
app:
	uv run streamlit run app/streamlit_app.py

# Check that the last successful replay is recent.
freshness:
	uv run python -m delay_ews.warehouse source freshness

# Everything below needs a LOCAL database holding the whole history, not Neon.
history: download tables
	uv run python -m delay_ews.ingest.replay --as-of 2018-10-31
	$(MAKE) transform

# Compare the models on the three backtests. Results go to reports/.
backtest:
	uv run python -m delay_ews.model.backtest

# Compare calibration methods and work out when acting on a risky order pays.
calibrate:
	uv run python -m delay_ews.model.calibrate

# Fit the chosen model on every order delivered before 1 June 2018 and save it in models/.
train:
	uv run python -m delay_ews.model.train

# Score the review classifiers on the development half of the hand labels. Run it again after every
# change to the prompt. Needs labels/review_labels.csv, and GEMINI_API_KEY in .env.
.PHONY: review-dev review-test review-agreement
review-dev: download
	uv run python -m delay_ews.reviews.evaluate dev

# Score the locked half once, after the prompt is final. Writes reports/REVIEW_RESULTS.md.
review-test: download
	uv run python -m delay_ews.reviews.evaluate test

# Compare your second round of labels, a week later, with the first.
review-agreement:
	uv run python -m delay_ews.reviews.evaluate agreement

# Score June to August 2018. This ran once and refuses to run again.
final-test:
	uv run python -m delay_ews.model.final_test

# Everything that needs your labels, in order: check them, score both classifiers, score the locked
# half once, then sort all low-rated reviews. If Gemini's daily limit stops it, run it again.
# To change the prompt first, use the single steps instead: see docs/PHASE6.md.
.PHONY: reviews review-topics
reviews: review-check review-dev review-test review-topics

# Sort every low-rated review with the chosen classifier, into dbt/seeds/review_labels.csv.
review-topics: download
	uv run python -m delay_ews.reviews.topics

# Redraw the charts in EVALUATION.md from reports/.
charts:
	uv run python -m delay_ews.model.charts

# Version 2: what customers complain about. None of this touches a database.
.PHONY: review-sample label-page review-check

# Choose the 400 reviews to label. This ran once: a new sample would throw the labels away.
review-sample: download
	uv run python -m delay_ews.reviews.sample

# Build the page for labelling by hand, data/processed/label_reviews.html.
label-page: download
	uv run python -m delay_ews.reviews.label_page

# Check labels/review_labels.csv, the file the page downloads.
review-check: download
	uv run python -m delay_ews.reviews.labels
