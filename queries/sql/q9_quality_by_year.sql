-- Q9. EDA over 39 years: missing values and outliers per year, the findings that shaped the design
-- (rotations need tails; cause fields only exist from mid-2003; extreme delays kept because AF is a ratio of sums).
select year(fl_date) yr, count(*) legs,
       round(avg(cancelled::int), 4)                         as cancelled,
       round(avg(diverted::int), 4)                          as diverted,
       round(avg((tail is null)::int), 4)                    as tail_missing,
       round(avg((dep_delay is null and not cancelled)::int), 4) as dep_delay_missing_operated,
       round(avg((bts_late_aircraft_delay is not null)::int), 4) as cause_fields_present,
       round(avg((linked)::int), 4)                          as linked_to_previous_leg,
       round(avg((same_station = false)::int), 4)            as aircraft_swap_or_gap,
       sum((dep_delay >= 600)::int)                          as delays_over_10h,
       max(dep_delay)                                        as max_dep_delay,
       round(median(dep_delay), 1)                           as median_dep_delay,
       round(quantile_cont(dep_delay, 0.95), 1)              as p95_dep_delay
from leg group by 1 order by 1;
