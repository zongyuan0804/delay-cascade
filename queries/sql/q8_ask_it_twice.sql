-- Q8. Ask it twice: mean inherited delay per operated ORD departure, Dec 2025.
-- Must equal the Spark DataFrame API value (data/gold/spark_run.json) and the Atlas MQL value (analysis/ask_it_twice.py).
select count(*) departures, round(avg(coalesce(inherited, 0)), 4) mean_inherited
from leg
where origin = 'ORD' and month = '2025-12' and not cancelled;
