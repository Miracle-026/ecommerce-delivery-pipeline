-- Grain: one row per order, including orders with no items.
with item_totals as (
    select
        order_id,
        count(*) as item_count,
        count(distinct seller_id) as seller_count,
        sum(price) as total_price,
        sum(freight) as total_freight
    from {{ ref('stg_order_items') }}
    group by order_id
),

-- One rule for orders with several sellers or products: the most expensive item decides.
-- "distinct on" keeps the first row of each order. The item number settles equal prices.
main_items as (
    select distinct on (order_id)
        order_id,
        seller_id as main_seller_id,
        product_id as main_product_id
    from {{ ref('stg_order_items') }}
    order by order_id, price desc, order_item_id
)

select
    orders.order_id,
    orders.customer_id,
    main_items.main_seller_id,
    main_items.main_product_id,
    orders.order_status,

    orders.purchased_at,
    orders.purchased_at::date as purchase_date,
    orders.approved_at,
    orders.shipped_at,
    orders.delivered_at,
    orders.estimated_date,

    coalesce(item_totals.item_count, 0) as item_count,
    coalesce(item_totals.seller_count, 0) as seller_count,
    item_totals.total_price,
    item_totals.total_freight,

    -- Compares dates, not times. Empty until the order is delivered.
    orders.delivered_at::date > orders.estimated_date as is_late,

    -- When anyone could first have known whether this order was late or on time.
    -- For an open order this can still be in the future, so always compare it with a time.
    case
        when orders.order_status in ('canceled', 'unavailable') then null
        -- Marked delivered, but the source has no date, so the outcome is never known.
        when orders.order_status = 'delivered' and orders.delivered_at is null then null
        when orders.delivered_at::date <= orders.estimated_date then orders.delivered_at
        -- Not here when the estimated day ended: late, whether or not it arrives later.
        else orders.estimated_date + 1
    end as outcome_known_at
from {{ ref('stg_orders') }} as orders
left join item_totals on orders.order_id = item_totals.order_id
left join main_items on orders.order_id = main_items.order_id
