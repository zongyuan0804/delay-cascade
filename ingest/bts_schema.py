"""One fixed schema for every bronze BTS file, whatever the source or year.

Old months have columns that are entirely empty (taxi times before 1995, cause minutes
before mid-2003), which pyarrow would type as `null`; Spark cannot read a folder whose
files disagree on types. Every writer casts to this schema; `python ingest/bts_schema.py`
rewrites any existing file that does not match.
"""
import glob, os, sys
import pyarrow as pa, pyarrow.parquet as pq

S, I, D = pa.string(), pa.int64(), pa.float64()
SCHEMA = pa.schema([
    ("FlightDate", S), ("Reporting_Airline", S), ("Tail_Number", S), ("Flight_Number_Reporting_Airline", I),
    ("Origin", S), ("Dest", S), ("OriginState", S), ("DestState", S),
    ("CRSDepTime", S), ("DepTime", S), ("DepDelay", D), ("TaxiOut", D), ("TaxiIn", D),
    ("CRSArrTime", S), ("ArrTime", S), ("ArrDelay", D), ("Cancelled", D), ("CancellationCode", S),
    ("Diverted", D), ("CRSElapsedTime", D), ("ActualElapsedTime", D), ("Distance", D),
    ("CarrierDelay", D), ("WeatherDelay", D), ("NASDelay", D), ("SecurityDelay", D), ("LateAircraftDelay", D)])


def conform(tbl):
    cols = [tbl.column(f.name).cast(f.type) if f.name in tbl.column_names
            else pa.nulls(tbl.num_rows, f.type) for f in SCHEMA]
    return pa.Table.from_arrays(cols, schema=SCHEMA)


if __name__ == "__main__":
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "bronze", "bts")
    fixed = 0
    for f in sorted(glob.glob(os.path.join(root, "bts_*.parquet"))):
        if not pq.read_schema(f).equals(SCHEMA):
            pq.write_table(conform(pq.read_table(f)), f + ".tmp", compression="zstd")
            os.replace(f + ".tmp", f); fixed += 1
    print(f"conformed {fixed} files")
