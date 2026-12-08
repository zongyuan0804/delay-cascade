-- Q2. Which hubs amplify most, and is it the schedule? Join cascades to legs (turn times) and dim_airport.
with turns as (
  select origin, median(sched_turn) as median_turn,
         avg((slack < 15)::int)       as share_slack_under_15
  from leg where linked group by origin),
hub as (
  select origin, count(*) cascades, sum(root_delay) root_min, sum(downstream_min) downstream_min
  from cas group by origin)
select a.iata, a.name, h.cascades,
       round(h.downstream_min / h.root_min, 3) as af,
       t.median_turn, round(t.share_slack_under_15, 3) as share_slack_under_15
from hub h join turns t using (origin) join apt a on a.iata = h.origin
where a.weather_set
order by af desc;
