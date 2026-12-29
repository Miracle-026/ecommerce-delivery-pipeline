-- Joins can silently drop or repeat rows. The order count and the money must not change.
with staging as (
    select
        (select count(*) from {{ ref('stg_orders') }}) as orders,
        (select sum(price + freight) from {{ ref('stg_order_items') }}) as money
),

fact as (
    select count(*) as orders, sum(total_price + total_freight) as money
    from {{ ref('fct_orders') }}
)

select staging.*, fact.orders as fact_orders, fact.money as fact_money
from staging
cross join fact
where (staging.orders, staging.money) is distinct from (fact.orders, fact.money)
