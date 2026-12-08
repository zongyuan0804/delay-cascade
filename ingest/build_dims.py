"""Build dim_airport and dim_carrier.

dim_airport: one row per BTS airport (IATA). Adds ICAO, IANA time zone, lat/lon
(airportsdata), 2025 departures, and the matching NOAA ISD station: same ICAO,
reporting in 2025, the largest 2025 file wins; else the nearest 2025 station
within 10 km. Marks the top-30 airports by departures as the weather set
(filter ISD to airport stations *before* downloading anything).
"""
import csv, json, math, os
import airportsdata, duckdb, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = lambda *p: os.path.join(ROOT, "data", *p)
TOP_N = 30

con = duckdb.connect()
# every airport that appears anywhere in 1987-2026 (so every leg can get a time zone);
# departures = 2025 departures, which still pick the top-30 weather set
ALL = D('bronze/bts/bts_*.parquet')
deps = con.sql(f"""select Origin iata, count(*) departures
                   from '{D('bronze/bts/bts_2025_*.parquet')}' group by 1""").df()
hist = con.sql(f"""select iata, count(*) legs_all_years, min(fl) first_month, max(fl) last_month,
                          any_value(st) state from (
                     select Origin iata, substr(FlightDate,1,7) fl, OriginState st from '{ALL}'
                     union all select Dest, substr(FlightDate,1,7), DestState from '{ALL}') group by 1""").df()
air = pd.merge(hist, deps, how="left", on="iata").fillna({"departures": 0})

ap = airportsdata.load("IATA")
# gaps in the airportsdata package, filled by hand from the FAA chart supplement
ap.setdefault("PBI", dict(icao="KPBI", name="Palm Beach International Airport", tz="America/New_York", lat=26.6832, lon=-80.0956))
# closed in 2010 and gone from airportsdata; the Florida panhandle is on Central time, so the state rule below would be wrong
ap.setdefault("PFN", dict(icao="KPFN", name="Panama City-Bay County International Airport (closed 2010)", tz="America/Chicago",
                          lat=30.2121, lon=-85.6828))
air["icao"] = air.iata.map(lambda c: ap.get(c, {}).get("icao"))
air["name"] = air.iata.map(lambda c: ap.get(c, {}).get("name"))
air["tz"] = air.iata.map(lambda c: ap.get(c, {}).get("tz"))
# closed / renamed airports that airportsdata no longer lists: time zone from the state
STATE_TZ = {"AK": "America/Anchorage", "HI": "Pacific/Honolulu", "AZ": "America/Phoenix", "CA": "America/Los_Angeles",
            "WA": "America/Los_Angeles", "OR": "America/Los_Angeles", "NV": "America/Los_Angeles", "ID": "America/Boise",
            "MT": "America/Denver", "WY": "America/Denver", "UT": "America/Denver", "CO": "America/Denver",
            "NM": "America/Denver", "ND": "America/Chicago", "SD": "America/Chicago", "NE": "America/Chicago",
            "KS": "America/Chicago", "OK": "America/Chicago", "TX": "America/Chicago", "MN": "America/Chicago",
            "IA": "America/Chicago", "MO": "America/Chicago", "AR": "America/Chicago", "LA": "America/Chicago",
            "WI": "America/Chicago", "IL": "America/Chicago", "MS": "America/Chicago", "AL": "America/Chicago",
            "TN": "America/Chicago", "IN": "America/Indiana/Indianapolis", "KY": "America/New_York",
            "PR": "America/Puerto_Rico", "VI": "America/St_Thomas", "GU": "Pacific/Guam", "TT": "Pacific/Saipan",
            "AS": "Pacific/Pago_Pago"}
air["tz_source"] = air.tz.notna().map({True: "airportsdata", False: None})
fill = air.tz.isna() & air.state.notna()
air.loc[fill, "tz"] = air.loc[fill, "state"].map(lambda s: STATE_TZ.get(s, "America/New_York"))
air.loc[fill, "tz_source"] = "state"
air["lat"] = air.iata.map(lambda c: ap.get(c, {}).get("lat"))
air["lon"] = air.iata.map(lambda c: ap.get(c, {}).get("lon"))

# ISD stations that actually have a 2025 file (from the S3 listing, metadata only)
size = {}
for line in open(D("bronze/isd/isd_2025_listing.txt")):
    k, s = line.split()
    size[k.split("/")[1][:-4]] = int(s)
st = []
for r in csv.DictReader(open(D("bronze/isd/isd-history.csv"))):
    sid = r["USAF"] + r["WBAN"]
    if sid in size and r["LAT"] and r["LON"]:
        st.append(dict(sid=sid, icao=r["ICAO"], name=r["STATION NAME"],
                       lat=float(r["LAT"]), lon=float(r["LON"]), bytes=size[sid]))
st = pd.DataFrame(st)


def km(a1, o1, a2, o2):
    p = math.pi / 180
    h = (math.sin((a2 - a1) * p / 2) ** 2 +
         math.cos(a1 * p) * math.cos(a2 * p) * math.sin((o2 - o1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(h))


def match(row):
    if row.icao:
        c = st[st.icao == row.icao].sort_values("bytes", ascending=False)
        if len(c):
            b = c.iloc[0]
            return pd.Series(dict(isd_station=b.sid, isd_bytes_2025=b.bytes, match="icao",
                                  match_km=round(km(row.lat, row.lon, b.lat, b.lon), 1)))
    if row.lat is not None and not pd.isna(row.lat):
        d = st.apply(lambda s: km(row.lat, row.lon, s.lat, s.lon), axis=1)
        i = d.idxmin()
        if d[i] <= 10:
            return pd.Series(dict(isd_station=st.sid[i], isd_bytes_2025=st.bytes[i],
                                  match="nearest", match_km=round(d[i], 1)))
    return pd.Series(dict(isd_station=None, isd_bytes_2025=None, match="none", match_km=None))


air = pd.concat([air, air.apply(match, axis=1)], axis=1)
air = air.sort_values("departures", ascending=False).reset_index(drop=True)
air["dep_rank"] = air.index + 1
air["weather_set"] = air.dep_rank <= TOP_N
air.to_parquet(D("silver/dim_airport.parquet"), index=False)

carriers = [  # BTS reporting carrier (IATA) -> ICAO prefix used in ADS-B callsigns
    ("WN", "SWA", "Southwest"), ("DL", "DAL", "Delta"), ("AA", "AAL", "American"),
    ("OO", "SKW", "SkyWest"), ("UA", "UAL", "United"), ("YX", "RPA", "Republic"),
    ("MQ", "ENY", "Envoy"), ("AS", "ASA", "Alaska"), ("B6", "JBU", "JetBlue"),
    ("OH", "JIA", "PSA"), ("F9", "FFT", "Frontier"), ("NK", "NKS", "Spirit"),
    ("G4", "AAY", "Allegiant"), ("HA", "HAL", "Hawaiian"), ("9E", "EDV", "Endeavor"),
    ("QX", "QXE", "Horizon"), ("ZW", "AWI", "Air Wisconsin"), ("C5", "UCA", "CommuteAir"),
    ("G7", "GJS", "GoJet"), ("PT", "PDT", "Piedmont"), ("YV", "ASH", "Mesa"), ("EV", "ASQ", "ExpressJet")]
pd.DataFrame(carriers, columns=["iata", "icao", "name"]).to_parquet(D("silver/dim_carrier.parquet"), index=False)

ws = air[air.weather_set]
summary = dict(
    bts_airports=len(air), with_tz=int(air.tz.notna().sum()),
    tz_from_state=int((air.tz_source == "state").sum()), legs_without_tz=int(air[air.tz.isna()].legs_all_years.sum()),
    isd_matched=int((air.match != "none").sum()), matched_by_icao=int((air.match == "icao").sum()),
    isd_2025_all_files=len(size), isd_2025_all_gb=round(sum(size.values()) / 1e9, 2),
    all_bts_airport_station_mb=round(air.isd_bytes_2025.fillna(0).sum() / 1e6, 1),
    weather_set_airports=len(ws), weather_set_mb=round(ws.isd_bytes_2025.sum() / 1e6, 1),
    weather_set_share_of_departures=round(ws.departures.sum() / air.departures.sum(), 3))
json.dump(summary, open(D("silver/dims_summary.json"), "w"), indent=1)
print(json.dumps(summary, indent=1))
print(air[air.match == "none"][["iata", "icao", "departures"]].to_string())
print(ws[["iata", "icao", "isd_station", "match_km", "departures"]].to_string())
