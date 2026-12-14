{{ config(materialized='view') }}

select
    block_no,
    year,
    month,
    make_date(year, month, 1) as month_start,
    temp_avg_c,
    temp_max_avg_c,
    temp_min_avg_c,
    precipitation_mm,
    sunshine_hours,
    snowfall_cm,
    humidity_avg_pct,
    wind_speed_avg_ms,
    pressure_sea_hpa
from {{ ref('stg_jma_monthly_observations') }}
