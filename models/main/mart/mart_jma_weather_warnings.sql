{{ config(materialized='table') }}

select
    reported_at,
    area_code,
    area_name,
    warning_code,
    warning_name,
    status,
    info_type,
    publishing_office,
    source_url
from {{ ref('stg_jma_weather_warnings') }}
order by reported_at, area_code, warning_code
