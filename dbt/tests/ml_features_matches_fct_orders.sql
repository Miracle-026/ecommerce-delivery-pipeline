-- Every order with items is in ml_features, and nothing else is.
select orders.order_id as fact_order, features.order_id as feature_order
from (select order_id from {{ ref('fct_orders') }} where item_count > 0) as orders
full join {{ ref('ml_features') }} as features on orders.order_id = features.order_id
where orders.order_id is null or features.order_id is null
