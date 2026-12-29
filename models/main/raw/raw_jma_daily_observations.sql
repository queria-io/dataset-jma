{# 気象官署の日別観測値（過去の気象データ・ダウンロードの CSV を整形したもの）
   元データ: https://www.data.jma.go.jp/risk/obsdl/
   daily_observations.py が観測所 × 約 30 年ごとに取得し、_source.daily_observations に残す #}

{{ config(materialized='ephemeral') }}

select * exclude (_unit)
from {{ source('jma_source', 'daily_observations') }}
