-- Q3. How much is weather? Join every hub departure (1995 on, when rotations exist) to the origin's weather in its scheduled UTC hour.
-- "starts": share of departures that become a root delay; "spreads": AF of the roots that did start.
with x as (
  select l.leg_id, l.own, l.is_root, w.wx_class,
         case when month(l.fl_date) in (6,7,8) then 'summer' when month(l.fl_date) in (12,1,2) then 'winter'
              else 'spring/fall' end as season
  from leg l
  join wx w on w.iata = l.origin and w.hour_utc = date_trunc('hour', l.crs_dep_utc)
  where not l.cancelled and l.dep_delay is not null and l.fl_date >= date '1995-01-01')
select x.wx_class, x.season,
       count(*)                                        as departures,
       round(avg(x.is_root::int), 3)                   as share_starting_a_delay,
       round(avg(case when x.is_root then x.own end), 1) as mean_root_delay_min,
       round(sum(c.downstream_min) / nullif(sum(c.root_delay), 0), 3) as af_of_those_delays
from x left join cas c on c.cascade_id = x.leg_id
group by all
order by x.season, departures desc;
