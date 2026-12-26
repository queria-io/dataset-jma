{{ config(materialized='table') }}

-- 1 つの電文は、現象（大雨・暴風など）ごとに、市町村等に出ている警報・注意報をすべて載せる。
-- 市町村等 × 電文の種類ごとに電文を順に並べ、同じ警報・注意報が続けて載っている間を 1 行にする。
-- 次の電文で解除されるか、別の段階に切り替わって載らなくなった時刻が終わりになる
with reports as (
    select
        *,
        regexp_extract(source_url, '_(VPWW\d+)_', 1) as telegram_type,
        dense_rank() over (
            partition by area_code, regexp_extract(source_url, '_(VPWW\d+)_', 1)
            order by reported_at, source_url
        ) as report_number
    from {{ ref('stg_jma_weather_warnings') }}
),

in_effect as (
    select
        *,
        report_number - row_number() over (
            partition by area_code, telegram_type, warning_code
            order by report_number
        ) as period_number
    from reports
    where status <> '解除'
),

periods as (
    select
        area_code,
        arg_max(area_name, report_number) as area_name,
        telegram_type,
        warning_code,
        arg_max(warning_name, report_number) as warning_name,
        -- 最初の電文が「継続」なら、取得を始める前に発表されている
        case when arg_min(status, report_number) <> '継続' then min(reported_at) end as started_at,
        max(report_number) as last_report_number
    from in_effect
    group by area_code, telegram_type, warning_code, period_number
),

report_times as (
    select distinct area_code, telegram_type, report_number, reported_at
    from reports
)

select
    periods.area_code,
    periods.area_name,
    periods.warning_code,
    periods.warning_name,
    periods.started_at,
    report_times.reported_at as ended_at,
    date_diff('minute', periods.started_at, report_times.reported_at) as duration_minutes
from periods
left join report_times
    on report_times.area_code = periods.area_code
    and report_times.telegram_type = periods.telegram_type
    and report_times.report_number = periods.last_report_number + 1
order by coalesce(started_at, ended_at), area_code, warning_code
