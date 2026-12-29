-- Grain: one row per calendar day, covering every purchase and estimated date in the data.
-- A chart by day can then show days with no orders.
select
    day::date as date_day,
    date_trunc('week', day)::date as week_start,
    date_trunc('month', day)::date as month_start,
    extract(isodow from day)::integer as weekday, -- 1 is Monday, 7 is Sunday
    trim(to_char(day, 'Day')) as weekday_name,
    extract(isodow from day) in (6, 7) as is_weekend
from generate_series('2016-01-01'::timestamp, '2018-12-31', interval '1 day') as day
