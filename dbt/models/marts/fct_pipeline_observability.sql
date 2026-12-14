with runs as (
    select
        run_date,
        count(*) as total_runs,
        count(*) filter (where status = 'success') as successful_runs,
        count(*) filter (where status = 'failed') as failed_runs,
        sum(laws_checked) as laws_checked,
        sum(laws_new) as laws_ingested,
        round(avg(duration_seconds), 2) as avg_duration_seconds
    from {{ source('operational', 'scrape_log') }}
    group by run_date
),

quality_daily as (
    select
        checked_date as run_date,
        count(*) as quality_checks_executed,
        count(*) filter (where not passed) as quality_checks_failed
    from {{ ref('stg_quality_results') }}
    group by checked_date
)

select
    coalesce(r.run_date, q.run_date) as report_date,
    coalesce(r.total_runs, 0) as total_runs,
    coalesce(r.successful_runs, 0) as successful_runs,
    coalesce(r.failed_runs, 0) as failed_runs,
    coalesce(r.laws_checked, 0) as laws_checked,
    coalesce(r.laws_ingested, 0) as laws_ingested,
    coalesce(r.avg_duration_seconds, 0) as avg_duration_seconds,
    coalesce(q.quality_checks_executed, 0) as quality_checks_executed,
    coalesce(q.quality_checks_failed, 0) as quality_checks_failed
from runs r
full outer join quality_daily q using (run_date)
order by report_date desc
