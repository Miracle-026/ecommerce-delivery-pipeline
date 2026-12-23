-- Run once as the Neon admin role. Passwords come from environment variables,
-- so no secret is stored in this file.
\getenv pipeline_password NEON_PIPELINE_PASSWORD
\getenv app_password NEON_APP_PASSWORD

CREATE ROLE pipeline_rw LOGIN PASSWORD :'pipeline_password';
CREATE ROLE app_ro LOGIN PASSWORD :'app_password';

-- Pipeline: may create and write tables in all four schemas.
GRANT USAGE, CREATE ON SCHEMA raw, staging, marts, ops TO pipeline_rw;

-- App: may only read marts and ops.
GRANT USAGE ON SCHEMA marts, ops TO app_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA marts, ops TO app_ro;
