-- Raw tables hold the source data under its own column names, misspellings included.
-- dbt staging fixes names later. Safe to run again: existing tables are left alone.
--
-- There are no foreign keys here, on purpose. A foreign key would reject a whole load over
-- one orphan row, and force a load order. dbt tests the relationships and reports them.
--
-- Source times have no time zone, so they use "timestamp". Our own run times use "timestamptz".

CREATE TABLE IF NOT EXISTS raw.orders (
    order_id                      text PRIMARY KEY,
    customer_id                   text NOT NULL,
    order_status                  text NOT NULL,
    order_purchase_timestamp      timestamp NOT NULL,
    order_approved_at             timestamp,
    order_delivered_carrier_date  timestamp,
    order_delivered_customer_date timestamp,
    order_estimated_delivery_date timestamp NOT NULL
);

CREATE TABLE IF NOT EXISTS raw.order_items (
    order_id            text,
    order_item_id       integer,
    product_id          text NOT NULL,
    seller_id           text NOT NULL,
    shipping_limit_date timestamp NOT NULL,
    price               numeric(10, 2) NOT NULL,
    freight_value       numeric(10, 2) NOT NULL,
    PRIMARY KEY (order_id, order_item_id)
);

-- One row per order. The same person has a new customer_id on every order,
-- so repeat buyers are found with customer_unique_id.
CREATE TABLE IF NOT EXISTS raw.customers (
    customer_id              text PRIMARY KEY,
    customer_unique_id       text NOT NULL,
    customer_zip_code_prefix text NOT NULL,  -- text keeps leading zeros
    customer_city            text NOT NULL,
    customer_state           text NOT NULL
);

CREATE TABLE IF NOT EXISTS raw.sellers (
    seller_id              text PRIMARY KEY,
    seller_zip_code_prefix text NOT NULL,
    seller_city            text NOT NULL,
    seller_state           text NOT NULL
);

CREATE TABLE IF NOT EXISTS raw.products (
    product_id                 text PRIMARY KEY,
    product_category_name      text,
    product_name_lenght        integer,
    product_description_lenght integer,
    product_photos_qty         integer,
    product_weight_g           integer,
    product_length_cm          integer,
    product_height_cm          integer,
    product_width_cm           integer
);

-- One row per postcode prefix. The source has about 1 million points, so Python
-- drops those outside Brazil and keeps the median of the rest.
CREATE TABLE IF NOT EXISTS raw.geolocation (
    geolocation_zip_code_prefix text PRIMARY KEY,
    geolocation_lat             double precision NOT NULL,
    geolocation_lng             double precision NOT NULL
);

-- review_id repeats across orders, so the key needs both columns.
CREATE TABLE IF NOT EXISTS raw.order_reviews (
    review_id               text,
    order_id                text,
    review_score            integer NOT NULL,
    review_comment_title    text,
    review_comment_message  text,
    review_creation_date    timestamp NOT NULL,
    review_answer_timestamp timestamp NOT NULL,
    PRIMARY KEY (review_id, order_id)
);

-- One row per pipeline run, including failed ones.
CREATE TABLE IF NOT EXISTS ops.pipeline_runs (
    run_id         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    as_of_date     date NOT NULL,
    status         text NOT NULL CHECK (status IN ('running', 'success', 'failed')),
    rows_inserted  integer NOT NULL DEFAULT 0,
    rows_updated   integer NOT NULL DEFAULT 0,
    rows_unchanged integer NOT NULL DEFAULT 0,
    started_at     timestamptz NOT NULL DEFAULT now(),
    finished_at    timestamptz,
    error          text
);
