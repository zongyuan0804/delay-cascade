-- Q1. Where does delay propagate? Amplification factor by the next turn's buffer, regional vs mainline.
-- AF is a ratio of sums (downstream minutes / root minutes), never a mean of per-cascade ratios.
with c as (
  select cas.*,
         case when carrier in ('OO','YX','MQ','OH','9E','EV','QX','ZW','C5','G7','PT','YV','XE','RU') then 'regional'
              when carrier in ('WN','F9','NK','G4','B6','SY','VX','FL','TZ') then 'low-cost'
              else 'mainline' end as carrier_type,
         case when next_turn_buffer is null then 'last leg of the day'
              when next_turn_buffer < 45 then '1: < 45 min'
              when next_turn_buffer < 60 then '2: 45-60'
              when next_turn_buffer < 90 then '3: 60-90'
              when next_turn_buffer < 120 then '4: 90-120'
              else '5: 120+' end as buffer
  from cas)
select coalesce(carrier_type, 'all carriers') as carrier_type, buffer,
       count(*)                                          as cascades,
       round(sum(downstream_min) / sum(root_delay), 3)   as af,
       round(sum(root_delay))                            as root_min,
       round(sum(downstream_min))                        as downstream_min,
       round(avg((n_downstream > 0)::int), 3)             as share_reaching_next_leg
from c
group by grouping sets ((carrier_type, buffer), (buffer))
order by 1, buffer;
