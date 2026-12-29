-- Grain: one row per order.
select
    order_id,
    customer_id,
    order_status,
    order_purchase_timestamp as purchased_at,
    order_approved_at as approved_at,
    order_delivered_carrier_date as shipped_at,
    order_delivered_customer_date as delivered_at,
    -- The source stores this date as midnight. A real date stops time comparisons by mistake.
    order_estimated_delivery_date::date as estimated_date
from {{ source('raw', 'orders') }}
