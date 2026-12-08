"""Check the AI step: replay, as plain MQL, the questions asked to Claude over the MongoDB MCP server.

Claude's answers (docs/mcp_demo.md) must match these numbers. Output: analysis/mcp_checks.json.
    source env.sh && python analysis/mcp_checks.py
"""
import datetime as dt, json, os
from pymongo import MongoClient

db = MongoClient(os.environ["MDB_URI"])[os.environ.get("MDB_DB", "delay_cascade")]
Q = {
  "1. Which airports have airline-relevant FAA programs right now?": ("airport_status", [
      {"$match": {"disrupted": True}}, {"$unwind": "$active"}, {"$match": {"active.airline_relevant": True}},
      {"$group": {"_id": "$_id", "programs": {"$addToSet": "$active.type"}, "updated_at": {"$max": "$updated_at"}}},
      {"$sort": {"_id": 1}}]),
  "2. Which 5 flights in the next 3 hours are most likely to inherit a delay, and why?": ("flight_risk", [
      {"$sort": {"p_inherit": -1}}, {"$limit": 5},
      {"$project": {"_id": 1, "dep_local": 1, "p_inherit": 1, "drivers": 1}}]),
  "3. Which hub gains most from 10 more minutes on short turns?": ("hub_profile", [
      {"$sort": {"buffer_roi": -1}}, {"$limit": 5},
      {"$project": {"buffer_roi": 1, "median_turn": 1, "af": 1}}]),
  "4. Disrupted hubs now vs their history": ("airport_status", [
      {"$match": {"disrupted": True}},
      {"$lookup": {"from": "hub_profile", "localField": "_id", "foreignField": "_id", "as": "h"}},
      {"$unwind": "$h"},
      {"$project": {"programs": {"$map": {"input": {"$filter": {"input": "$active", "cond": "$$this.airline_relevant"}},
                                          "in": "$$this.type"}}, "af": "$h.af", "median_turn": "$h.median_turn"}},
      {"$sort": {"af": -1}}]),
}
out = {}
for q, (coll, pipe) in Q.items():
    res = list(db[coll].aggregate(pipe))
    out[q] = dict(collection=coll, pipeline=pipe, result=res)
    print(q); [print("  ", r) for r in res]
json.dump(dict(at=dt.datetime.now(dt.timezone.utc), checks=out), open(os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "mcp_checks.json"), "w"), indent=1, default=str)
