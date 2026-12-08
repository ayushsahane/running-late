-- Each pattern has exactly one stop at each position.
select pattern_id, pos, count(*) as n
from {{ ref('mart_journey_pattern_stops') }}
group by pattern_id, pos
having count(*) > 1
