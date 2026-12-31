-- One row per Paris 2024 match, in the same columns as stg_matches.
-- The reports don't print shoot-out results, so penalty_result is always null.
with source as (
    select * from {{ source('paris_2024', 'matches') }}
),

typed as (
    select
        match_id,
        'Olympic Football Tournament' as tournament,
        2024 as tournament_year,
        try_cast(match_number as integer) as match_number,
        try_strptime(date, '%d %B %Y')::date as match_date,
        kickoff,
        stage,
        -- U+FFFD marks a character the PDF gives no text for.
        case when not contains(venue, chr(65533)) then venue end as venue,
        home_team_id,
        away_team_id,
        try_cast(home_score as integer) as home_score,
        try_cast(away_score as integer) as away_score,
        cast(null as varchar) as penalty_result,
        source_url,
        'fifa_pdf_oft24' as source_id,
        match_number as match_number_text,
        date as match_date_text,
        home_score as home_score_text,
        away_score as away_score_text,
        venue as venue_text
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
