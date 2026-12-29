-- Grain: one row per order with items.
-- What was already known about past orders at the moment this order was bought.
--
-- Two kinds of event go on one timeline: a purchase, and an outcome becoming known.
-- A running total along the timeline then only ever counts what came before.
with events as (
    select
        order_id,
        main_seller_id,
        purchased_at as event_at,
        0 as outcomes,
        0 as late_outcomes
    from {{ ref('fct_orders') }}
    where item_count > 0

    union all

    select
        order_id,
        main_seller_id,
        outcome_known_at as event_at,
        1 as outcomes,
        -- An order with a known outcome but no label never arrived, so it was late.
        case when coalesce(is_late, true) then 1 else 0 end as late_outcomes
    from {{ ref('fct_orders') }}
    where item_count > 0 and outcome_known_at is not null
),

running_totals as (
    select
        order_id,
        outcomes,
        sum(outcomes) over seller_so_far as seller_prior_orders,
        sum(late_outcomes) over seller_so_far as seller_prior_late,
        sum(outcomes) over platform_so_far as platform_prior_orders,
        sum(late_outcomes) over platform_so_far as platform_prior_late
    from events
    -- Sorting by "outcomes" puts a purchase before an outcome at the same second,
    -- so only strictly earlier outcomes are counted.
    window
        seller_so_far as (
            partition by main_seller_id
            order by event_at, outcomes
            rows between unbounded preceding and current row
        ),
        platform_so_far as (
            order by event_at, outcomes
            rows between unbounded preceding and current row
        )
)

select
    order_id,
    seller_prior_orders,
    seller_prior_late,
    platform_prior_orders,
    platform_prior_late
from running_totals
where outcomes = 0 -- keep the purchases
