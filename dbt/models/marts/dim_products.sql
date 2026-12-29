-- Grain: one row per product.
select
    product_id,
    product_category,
    weight_g,
    volume_cm3,
    name_length,
    description_length,
    photo_count
from {{ ref('stg_products') }}
