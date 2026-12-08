"""Download BTS Reporting Carrier On-Time Performance month by month.

For each month: download the PREZIP zip (~30 MB) with retries, read only the
columns the data model needs straight out of the zip (no CSV on disk), write one
Parquet file, delete the zip, and log sizes to a manifest.

    python ingest/download_bts.py 2025-01 2025-12            # one year
    python ingest/download_bts.py 1987-10 2026-09 --workers 4  # full history (BTS starts Oct 1987)
"""
import argparse, io, json, os, sys, threading, time, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
import pyarrow as pa, pyarrow.csv as pacsv, pyarrow.parquet as pq
import requests
from bts_schema import conform

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "bronze", "bts")  # bronze = raw, immutable, replayable
URL = ("https://transtats.bts.gov/PREZIP/"
       "On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{y}_{m}.zip")  # month NOT zero-padded

COLS = ["FlightDate", "Reporting_Airline", "Tail_Number", "Flight_Number_Reporting_Airline",
        "Origin", "Dest", "OriginState", "DestState",
        "CRSDepTime", "DepTime", "DepDelay", "TaxiOut", "TaxiIn", "CRSArrTime", "ArrTime", "ArrDelay",
        "Cancelled", "CancellationCode", "Diverted", "CRSElapsedTime", "ActualElapsedTime", "Distance",
        "CarrierDelay", "WeatherDelay", "NASDelay", "SecurityDelay", "LateAircraftDelay"]
STR = {c: pa.string() for c in ["FlightDate", "Reporting_Airline", "Tail_Number", "Origin", "Dest",
                                "OriginState", "DestState", "CRSDepTime", "DepTime", "CRSArrTime",
                                "ArrTime", "CancellationCode"]}


def fetch(url, tries=8):
    for i in range(tries):
        try:
            r = requests.get(url, timeout=120)
            if r.status_code == 404:  # PREZIP has no 1990-1999 files; those come from ingest/download_bts_1990s.py
                raise FileNotFoundError(url)
            r.raise_for_status()
            if not r.content.startswith(b"PK"):
                raise IOError("not a zip (BTS returned an HTML page)")
            return r.content
        except FileNotFoundError:
            raise
        except Exception as e:  # BTS drops connections; back off and retry
            print(f"  retry {i + 1}: {e}", flush=True)
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"failed: {url}")


def one_month(y, m, manifest):
    out = os.path.join(RAW, f"bts_{y}_{m:02d}.parquet")
    if os.path.exists(out):
        print(f"{y}-{m:02d} already done"); return
    t0 = time.time()
    blob = fetch(URL.format(y=y, m=m))
    zpath = os.path.join(RAW, f"tmp_{y}_{m}.zip")
    open(zpath, "wb").write(blob)
    with zipfile.ZipFile(zpath) as z:
        name = [n for n in z.namelist() if n.lower().endswith(".csv")][0]
        csv_bytes = z.getinfo(name).file_size
        with z.open(name) as f:
            tbl = pacsv.read_csv(f, read_options=pacsv.ReadOptions(encoding="latin-1"),  # a few 2001 tails are not UTF-8
                                 convert_options=pacsv.ConvertOptions(
                include_columns=COLS, column_types=STR))
    tbl = conform(tbl)
    pq.write_table(tbl, out + ".tmp", compression="zstd"); os.replace(out + ".tmp", out)
    os.remove(zpath)  # keep only the Parquet
    rec = dict(month=f"{y}-{m:02d}", rows=tbl.num_rows, zip_bytes=len(blob), csv_bytes=csv_bytes,
               csv_columns=None, parquet_bytes=os.path.getsize(out), seconds=round(time.time() - t0, 1))
    with LOCK:
        manifest.append(rec)
        json.dump(manifest, open(os.path.join(RAW, "manifest.json"), "w"), indent=1)
    print(json.dumps(rec), flush=True)


LOCK = threading.Lock()


def months(a, b):
    y, m = map(int, a.split("-")); y1, m1 = map(int, b.split("-"))
    while (y, m) <= (y1, m1):
        yield y, m
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("start"); ap.add_argument("end")
    ap.add_argument("--workers", type=int, default=1)
    a = ap.parse_args()
    os.makedirs(RAW, exist_ok=True)
    mpath = os.path.join(RAW, "manifest.json")
    manifest = json.load(open(mpath)) if os.path.exists(mpath) else []
    failed = []
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(one_month, y, m, manifest): (y, m) for y, m in months(a.start, a.end)}
        for f in as_completed(futs):
            try:
                f.result()
            except Exception as e:
                failed.append(futs[f]); print(f"FAILED {futs[f]}: {e}", flush=True)
    print(f"done; failed months: {sorted(failed)}", flush=True)
