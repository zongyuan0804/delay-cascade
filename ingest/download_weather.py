"""Download NOAA GHCNh hourly weather (Parquet, one file per station-year) for airport stations only.

NOAA froze ISD / Global Hourly at the end of Aug 2025 (both NCEI and the AWS mirror);
its successor GHCNh is current and ships per-station Parquet. Station id = USW000 + WBAN.

The station list comes from dim_airport (weather_set = top-30 airports by departures),
so the other ~12,800 stations are never downloaded ("filter early").

    python ingest/download_weather.py 2025 [--all]   # --all = every matched BTS airport
"""
import json, os, sys, time
from concurrent.futures import ThreadPoolExecutor
import pandas as pd, requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "bronze", "ghcnh")
URL = ("https://www.ncei.noaa.gov/oa/global-historical-climatology-network/hourly/access/"
       "by-year/{y}/parquet/GHCNh_{sid}_{y}.parquet")

y = int(sys.argv[1])
air = pd.read_parquet(os.path.join(ROOT, "data", "silver", "dim_airport.parquet"))
sel = air[air.isd_station.notna() & (air.weather_set | ("--all" in sys.argv))]
os.makedirs(os.path.join(OUT, str(y)), exist_ok=True)


def get(sid):
    path = os.path.join(OUT, str(y), f"GHCNh_{sid}_{y}.parquet")
    if os.path.exists(path):
        return sid, os.path.getsize(path)
    for i in range(5):
        try:
            r = requests.get(URL.format(y=y, sid=sid), timeout=120)
            if r.status_code == 404:  # station not reporting that year (e.g. DEN before the 1995 move)
                return sid, None
            r.raise_for_status()
            open(path, "wb").write(r.content)
            return sid, len(r.content)
        except Exception as e:
            print("retry", sid, e); time.sleep(3 * (i + 1))
    return sid, None


t0 = time.time()
with ThreadPoolExecutor(8) as ex:
    res = list(ex.map(get, ["USW000" + s[-5:] for s in sel.isd_station]))
done = [b for _, b in res if b]
print(json.dumps(dict(year=y, stations=len(sel), downloaded=len(done), mb=round(sum(done) / 1e6, 1),
                      seconds=round(time.time() - t0, 1))))
