-- Grain: one row per seller.
select
    seller_id,
    seller_zip_code_prefix as postcode,
    seller_city,
    seller_state
from {{ source('raw', 'sellers') }}
