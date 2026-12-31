-- One row per team. Nothing to cast.
select
    team_id,
    team_name,
    'men' as team_set
from {{ source('worldcup26', 'teams') }}
