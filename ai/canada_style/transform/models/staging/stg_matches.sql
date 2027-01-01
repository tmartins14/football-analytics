-- One row per match. cast_failed marks a row where a filled cell would not cast.
with source as (
    select * from {{ source('worldcup26', 'matches') }}
),

typed as (
    select
        match_id,
        'FIFA World Cup' as tournament,
        2026 as tournament_year,
        try_cast(match_number as integer) as match_number,
        try_strptime(date, '%d %B %Y')::date as match_date,
        kickoff,
        -- The PDFs use the single character "ﬁ", as in "Semi-ﬁnal".
        replace("group", 'ﬁ', 'fi') as stage,
        venue,
        home_team_id,
        away_team_id,
        try_cast(home_score as integer) as home_score,
        try_cast(away_score as integer) as away_score,
        penalty_result,
        source_url,
        'wc26_csv' as source_id,
        match_number as match_number_text,
        date as match_date_text,
        home_score as home_score_text,
        away_score as away_score_text
    from source
)

select
    *,
    (
        match_number is null
        or match_date is null
        or home_score is null
        or away_score is null
    ) as cast_failed
from typed
