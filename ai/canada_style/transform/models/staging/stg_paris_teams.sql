-- One row per Paris 2024 team. Nothing to cast.
select
    team_id,
    team_name,
    'women' as team_set
from {{ source('paris_2024', 'teams') }}
