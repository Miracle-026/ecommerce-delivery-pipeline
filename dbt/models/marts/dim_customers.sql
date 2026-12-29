-- Grain: one row per customer_id, which means one per order. The address belongs to the
-- order, because a person can move. Count people with customer_unique_id.
select
    customers.customer_id,
    customers.customer_unique_id,
    customers.postcode,
    customers.customer_city,
    customers.customer_state,
    postcodes.latitude,
    postcodes.longitude
from {{ ref('stg_customers') }} as customers
left join {{ ref('stg_postcodes') }} as postcodes
    on customers.postcode = postcodes.postcode
