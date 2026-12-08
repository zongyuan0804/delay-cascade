"""Bronze BTS for 1990-1999, which the BTS PREZIP folder does not carry.

Source: Harvard Dataverse, "Data Expo 2009: Airline on time data" (doi:10.7910/DVN/HG7NV7, CC0),
the same BTS on-time records as one bz2 CSV per year. Columns are renamed to the PREZIP names,
cast to the shared bronze schema, and split into one Parquet file per month like every other year.
Fields the Expo copy lacks (OriginState, DestState) are null.

    python ingest/download_bts_1990s.py 1990 1999
"""
import json, os, sys, time
import pyarrow as pa, pyarrow.compute as pc, pyarrow.csv as pacsv, pyarrow.parquet as pq
import requests
from bts_schema import conform

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "bronze", "bts")
FILE_ID = {1990: 1375002, 1991: 1375001, 1992: 1375000, 1993: 1374999, 1994: 1374998,
           1995: 1374997, 1996: 1374996, 1997: 1374995, 1998: 1374994, 1999: 1374993}
URL = "https://dataverse.harvard.edu/api/access/datafile/{}"
RENAME = {"UniqueCarrier": "Reporting_Airline", "TailNum": "Tail_Number", "FlightNum": "Flight_Number_Reporting_Airline"}
HHMM = ["CRSDepTime", "DepTime", "CRSArrTime", "ArrTime"]

for y in range(int(sys.argv[1]), int(sys.argv[2]) + 1):
    if all(os.path.exists(os.path.join(RAW, f"bts_{y}_{m:02d}.parquet")) for m in range(1, 13)):
        print(y, "already done"); continue
    t0 = time.time(); bz = os.path.join(RAW, f"tmp_{y}.csv.bz2")
    for i in range(6):
        try:
            with requests.get(URL.format(FILE_ID[y]), stream=True, timeout=300) as r:
                r.raise_for_status()
                with open(bz, "wb") as f:
                    for chunk in r.iter_content(1 << 20): f.write(chunk)
            break
        except Exception as e:
            print("retry", y, e, flush=True); time.sleep(10 * (i + 1))
    tbl = pacsv.read_csv(pa.input_stream(bz, compression="bz2"),
                         convert_options=pacsv.ConvertOptions(null_values=["NA", ""], strings_can_be_null=True,
                                                              column_types={c: pa.string() for c in HHMM + ["TailNum"]}))
    date = pc.binary_join_element_wise(
        pc.cast(tbl["Year"], pa.string()),
        pc.utf8_lpad(pc.cast(tbl["Month"], pa.string()), 2, "0"),
        pc.utf8_lpad(pc.cast(tbl["DayofMonth"], pa.string()), 2, "0"), "-")
    tbl = tbl.rename_columns([RENAME.get(c, c) for c in tbl.column_names]).append_column("FlightDate", date)
    month = tbl["Month"]
    for m in range(1, 13):
        part = conform(tbl.filter(pc.equal(month, m)))
        out = os.path.join(RAW, f"bts_{y}_{m:02d}.parquet")
        pq.write_table(part, out + ".tmp", compression="zstd"); os.replace(out + ".tmp", out)
    rec = dict(month=f"{y}", source="dataverse", rows=tbl.num_rows, zip_bytes=os.path.getsize(bz),
               seconds=round(time.time() - t0, 1))
    os.remove(bz)
    mpath = os.path.join(RAW, "manifest_1990s.json")
    man = json.load(open(mpath)) if os.path.exists(mpath) else []
    man.append(rec); json.dump(man, open(mpath, "w"), indent=1)
    print(json.dumps(rec), flush=True)
