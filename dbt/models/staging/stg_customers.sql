-- Grain: one row per customer_id, which Olist creates again for every order.
-- customer_unique_id is the person.
select
    customer_id,
    customer_unique_id,
    customer_zip_code_prefix as postcode,
    customer_city,
    customer_state
from {{ source('raw', 'customers') }}
