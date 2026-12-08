"""Bronze facts for the README and slides -> analysis/bronze_manifest.json."""
import glob, json, os
import duckdb
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = lambda p: os.path.join(ROOT, p)
m = json.load(open(P("data/bronze/bts/manifest.json")))
m90 = json.load(open(P("data/bronze/bts/manifest_1990s.json")))
rows_total = duckdb.sql(f"select count(*) from '{P('data/bronze/bts/bts_*.parquet')}'").fetchall()[0][0]
rows_prezip = sum(r["rows"] for r in m); csv_prezip = sum(r["csv_bytes"] or 0 for r in m)
rows_90s = sum(r["rows"] for r in m90)
wx = glob.glob(P("data/bronze/ghcnh/*/*.parquet"))
out = dict(months=len(glob.glob(P("data/bronze/bts/bts_*.parquet"))), rows_total=rows_total,
           prezip_months=len(m), prezip_rows=rows_prezip, prezip_zip_gb=round(sum(r["zip_bytes"] for r in m) / 1e9, 2),
           prezip_csv_gb=round(csv_prezip / 1e9, 1), rows_1990s=rows_90s, dataverse_bz2_gb=round(sum(r["zip_bytes"] for r in m90) / 1e9, 2),
           csv_gb_published=round((csv_prezip + rows_90s * csv_prezip / rows_prezip) / 1e9, 1),
           csv_note="1990s CSV estimated at the PREZIP bytes per row",
           bronze_parquet_gb=round(sum(os.path.getsize(f) for f in glob.glob(P("data/bronze/bts/bts_*.parquet"))) / 1e9, 2),
           weather_files=len(wx), weather_gb=round(sum(os.path.getsize(f) for f in wx) / 1e9, 2))
json.dump(out, open(P("analysis/bronze_manifest.json"), "w"), indent=1)
print(out)
