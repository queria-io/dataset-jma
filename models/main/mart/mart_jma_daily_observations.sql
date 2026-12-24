{{ config(materialized='table') }}

select
    block_no,
    observed_date,
    weather_day,
    weather_night,
    temp_avg_c,
    temp_max_c,
    temp_min_c,
    precipitation_mm,
    has_precipitation,
    sunshine_hours,
    snowfall_cm,
    snow_depth_cm
from {{ ref('stg_jma_daily_observations') }}
order by block_no, observed_date
