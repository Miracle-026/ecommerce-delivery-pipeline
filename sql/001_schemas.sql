-- Schemas group tables by purpose
CREATE SCHEMA IF NOT EXISTS raw;        -- data exactly as ingested
CREATE SCHEMA IF NOT EXISTS staging;    -- data cleaned and transformed for analysis
CREATE SCHEMA IF NOT EXISTS marts;      -- dbt: facts, dimensions, features, predictions
CREATE SCHEMA IF NOT EXISTS ops;        -- pipeline run log and monitoring
