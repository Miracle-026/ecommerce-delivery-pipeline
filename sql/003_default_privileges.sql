-- Run as pipeline_rw, not as the admin: a role sets its own defaults.
-- Tables the pipeline creates later become readable by the app automatically.
ALTER DEFAULT PRIVILEGES IN SCHEMA marts, ops
    GRANT SELECT ON TABLES TO app_ro;
