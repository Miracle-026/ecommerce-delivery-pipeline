-- One row per order and model version. A score is written once and never changed, so that
-- later comparisons with real outcomes use what the model said at the time.
-- On Neon the app can read this table without a new grant, because of sql/003.
CREATE TABLE IF NOT EXISTS marts.order_risk_predictions (
    order_id      text,
    model_version text,
    probability   double precision NOT NULL CHECK (probability BETWEEN 0 AND 1),
    is_flagged    boolean NOT NULL,  -- above the model card's 13.3% line
    scored_as_of  date NOT NULL,     -- the simulated date the database had reached
    scored_at     timestamptz NOT NULL DEFAULT now(),  -- the real time
    PRIMARY KEY (order_id, model_version)
);
