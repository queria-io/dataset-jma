{{ config(materialized='ephemeral') }}

-- 品質情報が正常値（8）と準正常値（5）の値だけを使い、資料不足値・疑問値・欠測は NULL にする
select
    block_no,
    observed_date,
    weather_day,
    weather_night,
    if(temp_avg_c_quality in (5, 8), temp_avg_c, null) as temp_avg_c,
    if(temp_max_c_quality in (5, 8), temp_max_c, null) as temp_max_c,
    if(temp_min_c_quality in (5, 8), temp_min_c, null) as temp_min_c,
    if(precipitation_mm_quality in (5, 8), precipitation_mm, null) as precipitation_mm,
    if(precipitation_mm_quality in (5, 8), not precipitation_mm_none, null) as has_precipitation,
    if(sunshine_hours_quality in (5, 8), sunshine_hours, null) as sunshine_hours,
    if(snowfall_cm_quality in (5, 8), snowfall_cm, null)::INTEGER as snowfall_cm,
    if(snow_depth_cm_quality in (5, 8), snow_depth_cm, null)::INTEGER as snow_depth_cm
from {{ ref('raw_jma_daily_observations') }}
