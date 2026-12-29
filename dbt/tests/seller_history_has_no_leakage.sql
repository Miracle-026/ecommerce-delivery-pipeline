-- The leakage test. For 100 sample orders, hide everything that happened after the
-- purchase, rebuild the seller history by plain counting, and compare with ml_features.
-- It shares no logic with int_seller_history, so the same mistake cannot be in both.
--
-- The sample starts in 2017, like the training data. md5 picks a fixed "random" sample.
with sample_orders as (
    select order_id, main_seller_id, purchased_at
    from {{ ref('fct_orders') }}
    where item_count > 0 and purchased_at >= '2017-01-01'
    order by md5(order_id)
    limit 100
),

-- Every earlier order, as it looked at the moment of the sample order's purchase.
visible as (
    select
        sample_orders.order_id as sample_id,
        past.main_seller_id = sample_orders.main_seller_id as same_seller,
        orders.estimated_date,
        orders.estimated_date + 1 < sample_orders.purchased_at as estimate_passed,
        case
            when orders.delivered_at < sample_orders.purchased_at then orders.delivered_at
        end as delivered_at,
        -- The replay shows a final status only once the estimated date has passed.
        case
            when orders.estimated_date + 1 < sample_orders.purchased_at
                then orders.order_status
        end as order_status,
        -- Status "delivered" with no delivery date at all: the outcome is never known.
        orders.order_status = 'delivered' and orders.delivered_at is null as date_missing
    from sample_orders
    inner join {{ ref('stg_orders') }} as orders
        on orders.purchased_at < sample_orders.purchased_at
    inner join {{ ref('fct_orders') }} as past
        on orders.order_id = past.order_id and past.item_count > 0
),

judged as (
    select
        sample_id,
        same_seller,
        coalesce(delivered_at::date <= estimated_date, false) as on_time,
        estimate_passed
        and coalesce(delivered_at::date > estimated_date, true) as late
    from visible
    where
        not date_missing
        and coalesce(order_status, 'open') not in ('canceled', 'unavailable')
),

rebuilt as (
    select
        sample_orders.order_id,
        count(*) filter (where same_seller and (on_time or late)) as seller_orders,
        count(*) filter (where same_seller and late) as seller_late,
        count(*) filter (where late)::float
            / nullif(count(*) filter (where on_time or late), 0) as platform_rate
    from sample_orders
    left join judged on sample_orders.order_id = judged.sample_id
    group by sample_orders.order_id
)

select
    rebuilt.*,
    features.seller_prior_orders,
    features.seller_prior_late_rate
from rebuilt
inner join {{ ref('ml_features') }} as features on rebuilt.order_id = features.order_id
where
    features.seller_prior_orders <> rebuilt.seller_orders
    or (features.seller_prior_late_rate is null) <> (rebuilt.platform_rate is null)
    or abs(
        features.seller_prior_late_rate
        - (rebuilt.seller_late + 20 * rebuilt.platform_rate) / (rebuilt.seller_orders + 20)
    ) > 1e-9
