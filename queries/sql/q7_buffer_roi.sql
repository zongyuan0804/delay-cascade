-- Q7. What a good answer changes: if a planner adds 10 minutes to every turn under 60 minutes,
-- how many inherited minutes disappear? First hop only (conservative), per hub and carrier, last full year.
-- new inherited = min(dep delay, max(inbound arrival delay - new slack, 0)), new slack = max(sched_turn + 10 - mtt, 0)
with base as (
  select origin, carrier, inherited,
         least(greatest(dep_delay, 0), greatest(coalesce(prev_arr_delay, 0) - greatest(sched_turn + 10 - mtt, 0), 0)) as inherited_new
  from leg
  where linked and not cancelled and sched_turn < 60 and fl_date >= date '2025-01-01' and fl_date < date '2026-01-01')
select origin, carrier, count(*) turns_under_60,
       round(sum(inherited - inherited_new))                         as minutes_saved,
       round(sum(inherited - inherited_new) / (count(*) * 10.0), 3)  as minutes_saved_per_buffer_minute,
       round(1 - sum(inherited_new) / nullif(sum(inherited), 0), 3)  as share_of_inherited_removed
from base
group by all
having count(*) >= 2000
order by minutes_saved_per_buffer_minute desc
limit 25;
