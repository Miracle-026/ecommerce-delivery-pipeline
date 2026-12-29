{{ config(materialized='view', post_hook=[]) }}
-- Grain: one row per purchase week and model version.
-- What the model predicted, against what happened. This is a view, because scoring runs after
-- dbt: a table would always miss the newest scores.
with today as (
    select max(as_of_date) as day
    from {{ source('ops', 'pipeline_runs') }}
    where status = 'success'
),

scored as (
    select
        date_trunc('week', orders.purchased_at)::date as week_start,
        predictions.model_version,
        predictions.probability,
        orders.order_id,
        orders.purchased_at,
        orders.is_late,
        -- Not delivered: either still inside its promise, or already past it.
        orders.is_late is null and orders.estimated_date >= today.day as is_open,
        orders.is_late is null and orders.estimated_date < today.day as is_overdue
    from {{ source('predictions', 'order_risk_predictions') }} as predictions
    inner join {{ ref('fct_orders') }} as orders on predictions.order_id = orders.order_id
    cross join today
    where orders.order_status not in ('canceled', 'unavailable')
),

ranked as (
    select
        *,
        -- Ranks only delivered orders, because only they have a label, as in the final test.
        -- The older order wins a tie, as in delay_ews.model.evaluate.
        row_number() over (
            partition by week_start, model_version, is_late is null
            order by probability desc, purchased_at, order_id
        ) as risk_rank,
        count(*) over (partition by week_start, model_version, is_late is null) as group_size
    from scored
),

weeks as (
    select
        week_start,
        model_version,
        count(*) as orders,
        count(is_late) as delivered_orders,
        count(*) filter (where is_late) as late_orders,
        count(*) filter (where is_overdue) as overdue_orders,
        count(*) filter (where is_open) as open_orders,
        -- Both rates describe the same delivered orders, so they can be compared.
        avg(probability) filter (where is_late is not null) as predicted_late_rate,
        avg(is_late::int)::float as actual_late_rate,
        count(is_late) filter (where risk_rank <= ceil(group_size * 0.1)) as top10_orders,
        count(*) filter (where is_late and risk_rank <= ceil(group_size * 0.1)) as top10_late
    from ranked
    group by week_start, model_version
)

select
    *,
    -- 1 means the riskiest 10% are late no more often than the rest. Empty if none were late.
    top10_late::float / nullif(top10_orders, 0) / nullif(actual_late_rate, 0) as top10_lift,
    -- On-time orders arrive first, so a young week always looks too good. Its figures count
    -- once at most 2% of its orders are still open.
    open_orders <= 0.02 * orders as is_settled
from weeks
