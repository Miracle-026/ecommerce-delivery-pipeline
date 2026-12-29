-- Grain: one row per postcode prefix, with its median point.
select
    geolocation_zip_code_prefix as postcode,
    geolocation_lat as latitude,
    geolocation_lng as longitude
from {{ source('raw', 'geolocation') }}
