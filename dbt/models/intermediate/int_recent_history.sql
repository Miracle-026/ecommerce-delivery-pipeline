-- Grain: one row per order with items.
-- Three experimental features: how deliveries were going just before this order was bought.
-- Only seller_open_orders helped the model that ships, so only that one is in ml_features.
--
-- The same timeline idea as int_seller_history, with two differences. The late rates look
-- back a fixed number of days, and open orders count +1 at purchase and -1 when they close.
with orders as (
    select
        fct_orders.order_id,
        fct_orders.main_seller_id,
        customers.customer_state,
        fct_orders.purchased_at,
        fct_orders.outcome_known_at,
        case when coalesce(fct_orders.is_late, true) then 1 else 0 end as was_late,
        -- Delivered, or not here when the estimated day ended. This uses no final status,
        -- because at the time nobody knew that an open order would be canceled.
        least(
            fct_orders.delivered_at, (fct_orders.estimated_date + 1)::timestamp
        ) as closed_at
    from {{ ref('fct_orders') }} as fct_orders
    inner join {{ ref('dim_customers') }} as customers
        on fct_orders.customer_id = customers.customer_id
    where fct_orders.item_count > 0
),

events as (
    select
        order_id, main_seller_id, customer_state,
        purchased_at as event_at,
        true as is_purchase, 0 as outcomes, 0 as late_outcomes, 1 as open_change
    from orders

    union all

    select
        order_id, main_seller_id, customer_state,
        outcome_known_at as event_at,
        false as is_purchase, 1 as outcomes, was_late as late_outcomes, 0 as open_change
    from orders
    where outcome_known_at is not null

    union all

    select
        order_id, main_seller_id, customer_state,
        closed_at as event_at,
        false as is_purchase, 0 as outcomes, 0 as late_outcomes, -1 as open_change
    from orders
),

windows as (
    select
        order_id,
        is_purchase,
        sum(outcomes) over last_14_days as platform_orders,
        sum(late_outcomes) over last_14_days as platform_late,
        sum(outcomes) over state_30_days as state_orders,
        sum(late_outcomes) over state_30_days as state_late,
        sum(open_change) over seller_so_far as seller_open_orders
    from events
    -- Stopping one second before the purchase keeps only strictly earlier events.
    window
        last_14_days as (
            order by event_at
            range between interval '14 days' preceding and interval '1 second' preceding
        ),
        state_30_days as (
            partition by customer_state
            order by event_at
            range between interval '30 days' preceding and interval '1 second' preceding
        ),
        seller_so_far as (
            partition by main_seller_id
            order by event_at
            range between unbounded preceding and interval '1 second' preceding
        )
),

rates as (
    select
        *,
        platform_late::float / nullif(platform_orders, 0) as platform_late_14d
    from windows
    where is_purchase
)

select
    order_id,
    platform_late_14d,
    -- Pulled towards the platform's rate, as in seller_prior_late_rate, because a small
    -- state may have only a few orders in 30 days.
    (coalesce(state_late, 0) + 20 * platform_late_14d)
        / (coalesce(state_orders, 0) + 20) as state_late_30d,
    coalesce(seller_open_orders, 0)::integer as seller_open_orders
from rates
