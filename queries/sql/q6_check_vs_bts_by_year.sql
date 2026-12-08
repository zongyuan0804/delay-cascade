-- Q6. Results checked against the source, by year: our inherited delay (from rotations) vs the
-- late-aircraft minutes airlines report to BTS (only filed when arrival >= 15 min late, from mid-2003).
select year(fl_date) yr, count(*) legs_compared,
       round(corr(inherited, bts_late_aircraft_delay), 3)                 as correlation,
       round(sum(inherited) / sum(bts_late_aircraft_delay), 3)            as minutes_ratio_ours_to_bts,
       round(avg(((inherited >= 15) = (bts_late_aircraft_delay >= 15))::int), 3) as same_yes_no_call
from leg
where linked and arr_delay >= 15 and bts_late_aircraft_delay is not null
group by 1 order by 1;
