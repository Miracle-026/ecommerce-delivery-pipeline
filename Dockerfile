# One image for the pipeline and the app. `make demo` starts both.
FROM astral/uv:0.14.0-python3.12-trixie-slim

# Run as an ordinary user, so a bug in the app cannot act as root.
RUN useradd --create-home app && mkdir -p /app/data && chown -R app /app
USER app
WORKDIR /app

# Packages first: they change rarely, so Docker can reuse this slow step when only code changes.
COPY --chown=app pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache

COPY --chown=app . .
RUN uv sync --locked --no-dev --no-cache

ENV PATH="/app/.venv/bin:$PATH"
EXPOSE 8501
CMD ["streamlit", "run", "app/streamlit_app.py", "--server.address=0.0.0.0", "--server.headless=true"]
