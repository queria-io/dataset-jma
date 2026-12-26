{{ config(materialized='ephemeral') }}

-- 訓練と試験の電文は除く。1 行を 1 つの電文の市町村等 × 警報・注意報にする
select
    reported_at,
    publishing_office,
    info_type,
    unnest(items, recursive := true),
    url as source_url
from {{ ref('raw_jma_weather_warnings') }}
where control_status = '通常'
