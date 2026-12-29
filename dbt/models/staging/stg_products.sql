-- Grain: one row per product.
select
    products.product_id,
    coalesce(names.category_english, 'unknown') as product_category,
    -- A weight of 0 g is a missing value, not a weightless product.
    nullif(products.product_weight_g, 0) as weight_g,
    products.product_length_cm * products.product_height_cm * products.product_width_cm
        as volume_cm3,
    -- These two fix the source's misspelling, "lenght".
    products.product_name_lenght as name_length,
    products.product_description_lenght as description_length,
    products.product_photos_qty as photo_count
from {{ source('raw', 'products') }} as products
left join {{ ref('product_category_names') }} as names
    on products.product_category_name = names.category_portuguese
