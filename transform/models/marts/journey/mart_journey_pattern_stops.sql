-- Each stopping pattern's stops in order, with typical minutes from the first stop.
with st as (
    select s.trip_id, s.stop_id, s.stop_sequence,
           coalesce(s.arrival_s, s.departure_s)   as arr_s,
           coalesce(s.departure_s, s.arrival_s)   as dep_s
    from {{ ref('stg_stop_times') }} s
    where s.city = 'adelaide'
),

positioned as (
    select t.pattern_id,
           row_number() over (partition by st.trip_id order by st.stop_sequence) as pos,
           st.stop_id,
           st.arr_s - t.start_s as arr_offset_s,
           st.dep_s - t.start_s as dep_offset_s
    from st
    join {{ ref('int_journey_trips') }} t using (trip_id)
)

select pattern_id,
       pos,
       any_value(stop_id)                        as stop_id,
       cast(median(arr_offset_s) as integer)     as arr_offset_s,
       cast(median(dep_offset_s) as integer)     as dep_offset_s
from positioned
group by pattern_id, pos
