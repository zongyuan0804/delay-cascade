"""Write analysis/cloud_runs.json: every Dataproc Serverless batch of this project with run time and usage,
plus the local 2025 baseline, so slides and README read the scale-out numbers from one place."""
import json, os, subprocess
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env = dict(l.split("=", 1) for l in subprocess.run(["bash", "-c", f"source '{ROOT}/cloud/env.sh' && env"],
           capture_output=True, text=True).stdout.splitlines() if "=" in l)
out = subprocess.run(["gcloud", "dataproc", "batches", "list", "--project", env["PROJECT"], "--region", env["REGION"],
                      "--format=json"], capture_output=True, text=True).stdout
runs = []
for b in json.loads(out):
    u = b.get("runtimeInfo", {}).get("approximateUsage", {})
    props = b.get("runtimeConfig", {}).get("properties", {})
    from datetime import datetime
    t = lambda s: datetime.fromisoformat(s.replace("Z", "+00:00"))
    runs.append(dict(batch=b["name"].split("/")[-1], state=b["state"], args=b.get("pysparkBatch", {}).get("args", []),
                     minutes=round((t(b["stateTime"]) - t(b["createTime"])).total_seconds() / 60, 1),
                     executors=props.get("spark:spark.executor.instances"), executor_cores=props.get("spark:spark.executor.cores"),
                     dcu_hours=round(int(u.get("milliDcuSeconds", 0)) / 1000 / 3600, 2),
                     shuffle_gb_hours=round(int(u.get("shuffleStorageGbSeconds", 0)) / 3600, 2)))
local = json.load(open(os.path.join(ROOT, "data/local_2025/spark_run_local_2025.json")))
full = json.load(open(os.path.join(ROOT, "data/gold/spark_run.json")))
res = dict(local_2025=dict(master=local["master"], seconds=local["seconds_total"], legs=local["legs"]),
           cloud_full=dict(seconds=full["seconds_total"], legs=full["legs"], cores=full["cores"], executors=full["executors"],
                           cascades=full["cascades"]),
           batches=sorted(runs, key=lambda r: r["batch"]),
           dcu_hours_total=round(sum(r["dcu_hours"] for r in runs), 2),
           price_note="Dataproc Serverless standard tier list price about $0.06 per DCU-hour plus shuffle storage")
json.dump(res, open(os.path.join(ROOT, "analysis/cloud_runs.json"), "w"), indent=1)
print(json.dumps(res, indent=1))
