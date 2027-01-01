-- Every value read from FIFA's PDFs equals the facts table. verify_fifa.py writes
-- the file first. Unreadable values are listed in the file and are not compared.
{{ config(tags = ['release']) }}

select checks.match_id, checks.team_id, checks.metric_id, checks.pdf_value, facts.value
from (
    select unnest(rows, recursive := true)
    from read_json('{{ var("fifa_check_path") }}', columns = {
        rows: 'STRUCT(match_id VARCHAR, team_id VARCHAR, metric_id VARCHAR, pdf_value DOUBLE)[]'
    })
) as checks
left join {{ ref('fct_team_match_metric') }} as facts
    on checks.match_id = facts.match_id
    and checks.team_id = facts.team_id
    and checks.metric_id = facts.metric_id
    and facts.source_id = 'wc26_csv'
where checks.pdf_value is not null
    and facts.value is distinct from checks.pdf_value
