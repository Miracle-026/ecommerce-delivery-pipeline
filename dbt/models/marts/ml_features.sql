-- Grain: one row per order with items. Model inputs only, all known at purchase.
-- Approval, pickup, delivery, reviews and status must never be added here.
with item_details as (
    select
        items.order_id,
        sum(products.weight_g) as total_weight_g,
        sum(products.volume_cm3) as total_volume_cm3,
        -- The longest distance if there are several sellers. Unknown points are ignored.
        max({{ distance_km(
            'sellers.latitude', 'sellers.longitude',
            'customers.latitude', 'customers.longitude'
        ) }}) as distance_km
    from {{ ref('stg_order_items') }} as items
    inner join {{ ref('fct_orders') }} as orders on items.order_id = orders.order_id
    inner join {{ ref('dim_customers') }} as customers
        on orders.customer_id = customers.customer_id
    inner join {{ ref('dim_sellers') }} as sellers on items.seller_id = sellers.seller_id
    inner join {{ ref('dim_products') }} as products on items.product_id = products.product_id
    group by items.order_id
),

history as (
    select
        order_id,
        seller_prior_orders,
        seller_prior_late,
        platform_prior_late::float / nullif(platform_prior_orders, 0) as platform_late_rate
    from {{ ref('int_seller_history') }}
)

select
    orders.order_id,

    -- The promise and the route
    orders.estimated_date - orders.purchase_date as promised_days,
    item_details.distance_km,
    customers.customer_state,
    sellers.seller_state,
    customers.customer_state = sellers.seller_state as same_state,

    -- The basket
    orders.item_count,
    orders.seller_count,
    orders.total_price::float as total_price,
    orders.total_freight::float as total_freight,
    (orders.total_freight / nullif(orders.total_price, 0))::float as freight_ratio,
    item_details.total_weight_g,
    item_details.total_volume_cm3,
    products.product_category,

    -- The moment of purchase
    extract(isodow from orders.purchased_at)::integer as purchase_weekday, -- 1 is Monday
    extract(hour from orders.purchased_at)::integer as purchase_hour,

    -- The seller's record so far. The 20 imaginary orders at the platform's rate stop
    -- one late order from giving a new seller a 100% late rate.
    history.seller_prior_orders,
    (history.seller_prior_late + 20 * history.platform_late_rate)
        / (history.seller_prior_orders + 20) as seller_prior_late_rate,

    -- Bought from this seller and not yet delivered or overdue.
    recent.seller_open_orders
from {{ ref('fct_orders') }} as orders
inner join item_details on orders.order_id = item_details.order_id
inner join history on orders.order_id = history.order_id
inner join {{ ref('int_recent_history') }} as recent on orders.order_id = recent.order_id
inner join {{ ref('dim_customers') }} as customers
    on orders.customer_id = customers.customer_id
inner join {{ ref('dim_sellers') }} as sellers on orders.main_seller_id = sellers.seller_id
inner join {{ ref('dim_products') }} as products
    on orders.main_product_id = products.product_id
