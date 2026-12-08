-- Q4. 1987-2026: has the network become tighter, and does delay travel further now?
-- Tail numbers are sparse before 1995, so rotations (and AF) start then; tail_coverage shows it.
with l as (
  select year(fl_date) yr, count(*) legs,
         avg((tail is not null)::int) tail_coverage,
         avg(case when linked then sched_turn end) mean_sched_turn,
         avg(case when linked then (slack < 15)::int end) share_slack_under_15,
         sum(greatest(dep_delay, 0)) dep_delay_min,
         sum(inherited) inherited_min,
         sum(bts_late_aircraft_delay) bts_late_min,
         sum(bts_carrier_delay + bts_weather_delay + bts_nas_delay + bts_security_delay + bts_late_aircraft_delay) bts_all_min
  from leg group by 1),
c as (select year(fl_date) yr, sum(downstream_min) / sum(root_delay) af from cas group by 1)
select l.yr, l.legs, round(l.tail_coverage, 3) tail_coverage,
       round(l.mean_sched_turn, 1) mean_sched_turn, round(l.share_slack_under_15, 3) share_slack_under_15,
       round(l.inherited_min / nullif(l.dep_delay_min, 0), 3) inherited_share_ours,
       round(l.bts_late_min / nullif(l.bts_all_min, 0), 3)   late_aircraft_share_bts,
       round(c.af, 3) af
from l left join c using (yr)
order by yr;
