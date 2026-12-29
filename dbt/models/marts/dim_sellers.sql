-- Grain: one row per seller.
select
    sellers.seller_id,
    sellers.postcode,
    sellers.seller_city,
    sellers.seller_state,
    postcodes.latitude,
    postcodes.longitude
from {{ ref('stg_sellers') }} as sellers
left join {{ ref('stg_postcodes') }} as postcodes
    on sellers.postcode = postcodes.postcode
