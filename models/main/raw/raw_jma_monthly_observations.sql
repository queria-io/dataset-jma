{# 気象官署の月別観測値（過去の気象データ検索の月別値ページ monthly_s3.php を整形したもの）
   元データ: https://www.data.jma.go.jp/stats/etrn/index.php
   main.py が気象官署ごと・要素ごとに観測開始年からの月別値を取得し、
   観測所×年月で .queria/jma_monthly_observations.ndjson に保存する #}

{{
    config(
        materialized='table'
    )
}}

select *
from read_json(
    '.queria/jma_monthly_observations.ndjson',
    format='newline_delimited',
    columns={
        'block_no': 'VARCHAR',
        'year': 'INTEGER',
        'month': 'INTEGER',
        'temp_avg_c': 'DOUBLE',
        'temp_max_avg_c': 'DOUBLE',
        'temp_min_avg_c': 'DOUBLE',
        'wind_speed_avg_ms': 'DOUBLE',
        'pressure_sea_hpa': 'DOUBLE',
        'humidity_avg_pct': 'INTEGER',
        'sunshine_hours': 'DOUBLE',
        'precipitation_mm': 'DOUBLE',
        'snowfall_cm': 'INTEGER'
    }
)
