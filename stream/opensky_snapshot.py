"""One OpenSky /states/all snapshot over the contiguous U.S. (anonymous: 4 of 400 daily credits).

Measures the hard join: ADS-B callsigns use ICAO airline codes (UAL1234) while BTS uses IATA
carrier + flight number (UA 1234). Maps through dim_carrier and reports the match rate.
Lands the raw snapshot in data/landing/opensky/ for the streaming job to pick up later.

    python stream/opensky_snapshot.py
"""
import json, os, re
from datetime import datetime, timezone
import pandas as pd, requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "landing", "opensky")
os.makedirs(OUT, exist_ok=True)
r = requests.get("https://opensky-network.org/api/states/all",
                 params=dict(lamin=24.4, lomin=-125.0, lamax=49.4, lomax=-66.9), timeout=60)
r.raise_for_status()
js = r.json()
stamp = datetime.fromtimestamp(js["time"], timezone.utc).strftime("%Y%m%dT%H%M%SZ")
json.dump(js, open(os.path.join(OUT, f"{stamp}.json"), "w"))

cols = ["icao24", "callsign", "origin_country", "time_position", "last_contact", "lon", "lat", "baro_alt",
        "on_ground", "velocity", "track", "vrate", "sensors", "geo_alt", "squawk", "spi", "source"]
s = pd.DataFrame([x[:17] for x in js["states"]], columns=cols)
s["callsign"] = s.callsign.str.strip()
car = pd.read_parquet(os.path.join(ROOT, "data/silver/dim_carrier.parquet"))
icao2iata = dict(zip(car.icao, car.iata))
m = s.callsign.str.extract(r"^([A-Z]{3})(\d{1,4})[A-Z]?$")
s["icao_prefix"], s["num"] = m[0], m[1]
s["bts_carrier"] = s.icao_prefix.map(icao2iata)
s["bts_flight"] = s.bts_carrier + s.num.str.lstrip("0")
air = s[~s.on_ground.astype(bool)]
res = dict(snapshot_utc=stamp, aircraft=len(s), airborne=len(air),
           airline_pattern=int(air.icao_prefix.notna().sum()),
           mapped_to_bts_carrier=int(air.bts_carrier.notna().sum()),
           mapped_share_of_airborne=round(air.bts_carrier.notna().mean(), 3),
           top_unmapped_prefixes=air[air.icao_prefix.notna() & air.bts_carrier.isna()].icao_prefix.value_counts().head(8).to_dict(),
           examples=air[air.bts_carrier.notna()][["callsign", "bts_flight"]].head(5).values.tolist(),
           credits_remaining=r.headers.get("X-Rate-Limit-Remaining"))
json.dump(res, open(os.path.join(ROOT, "analysis/opensky_snapshot.json"), "w"), indent=1)
print(json.dumps(res, indent=1))
