{# 気象警報・注意報の電文。weather_warnings.py が発表日ごとに取得し、_source.weather_warning_telegrams に残す #}

{{ config(materialized='ephemeral') }}

select * exclude (_unit)
from {{ source('jma_source', 'weather_warning_telegrams') }}
