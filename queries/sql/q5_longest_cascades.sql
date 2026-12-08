-- Q5. The worst cascades on record: longest chains, with each leg listed (window functions over the rotation).
with top as (
  select cascade_id, fl_date, carrier, tail, origin, root_delay, n_downstream, downstream_min, af
  from cas where n_downstream > 0
  order by n_downstream desc, downstream_min desc limit 10),
legs as (
  select t.cascade_id, l.leg_seq, l.origin || '-' || l.dest as hop, l.inherited, l.own,
         row_number() over (partition by t.cascade_id order by l.leg_seq) as hop_no
  from top t join leg l on l.root_leg_id = t.cascade_id and l.fl_date between t.fl_date and t.fl_date + 1
  where l.is_root or l.downstream)
select t.fl_date, t.carrier, t.tail, t.root_delay, t.n_downstream, round(t.downstream_min) downstream_min,
       round(t.af, 2) af,
       string_agg(hop || ' (' || cast(round(coalesce(case when hop_no = 1 then own else inherited end, 0)) as int) || ')', ' > '
                  order by hop_no) as chain
from top t join legs using (cascade_id)
group by all
order by n_downstream desc, downstream_min desc;
