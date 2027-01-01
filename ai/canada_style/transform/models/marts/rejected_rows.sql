-- Every source row kept out of the marts, with the reason.
select
    source_id,
    source_table,
    match_id,
    team_id,
    metric_id,
    value_text,
    reject_reason as reason
from {{ ref('stg_team_metrics') }}
where reject_reason is not null

union all

select
    source_id,
    'matches' as source_table,
    match_id,
    null as team_id,
    null as metric_id,
    concat_ws(' | ', match_number_text, match_date_text, home_score_text, away_score_text) as value_text,
    'cast_failed' as reason
from {{ ref('stg_matches') }}
where cast_failed

union all

select
    'wc26_csv' as source_id,
    'match_teams' as source_table,
    match_id,
    team_id,
    null as metric_id,
    score_text as value_text,
    'cast_failed' as reason
from {{ ref('stg_match_teams') }}
where score is null

union all

select
    source_id,
    'paris_matches' as source_table,
    match_id,
    null as team_id,
    null as metric_id,
    concat_ws(' | ', match_number_text, match_date_text, home_score_text, away_score_text) as value_text,
    'cast_failed' as reason
from {{ ref('stg_paris_matches') }}
where cast_failed

union all

-- The match is kept with a blank venue.
select
    source_id,
    'paris_matches' as source_table,
    match_id,
    null as team_id,
    null as metric_id,
    venue_text as value_text,
    'unreadable_in_pdf' as reason
from {{ ref('stg_paris_matches') }}
where venue is null
