"""Poll the FAA NAS Status feed once a minute and land each snapshot as one NDJSON file.

Each line is one normalized event: {snapshot_ts, feed_update_time, airport, event_type,
reason, ...type-specific fields}. Spark Structured Streaming reads the landing folder as a
file stream (stream/faa_stream.py). Raw XML is kept (gzipped) for replay.

    python stream/faa_poller.py [--interval 60] [--max-polls N]
"""
import argparse, gzip, json, os, re, time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LAND = os.path.join(ROOT, "data", "landing", "faa")
RAW = os.path.join(ROOT, "data", "bronze", "faa")
URL = "https://nasstatus.faa.gov/api/airport-status-information"


def minutes(txt):
    """'2 hours and 46 minutes' -> 166 ; '45 minutes' -> 45 ; None -> None"""
    if not txt:
        return None
    h = re.search(r"(\d+)\s*hour", txt)
    m = re.search(r"(\d+)\s*minute", txt)
    if not h and not m:
        return None
    return (int(h.group(1)) * 60 if h else 0) + (int(m.group(1)) if m else 0)


def t(el, tag):
    x = el.find(tag)
    return x.text.strip() if x is not None and x.text else None


def parse(xml_text, snap):
    root = ET.fromstring(xml_text)
    upd = t(root, "Update_Time")
    out = []
    for dt in root.findall("Delay_type"):
        name = t(dt, "Name") or ""
        base = dict(snapshot_ts=snap, feed_update_time=upd, feed_section=name)
        for g in dt.iter("Ground_Delay"):
            out.append(dict(base, airport=t(g, "ARPT"), event_type="GDP", reason=t(g, "Reason"),
                            avg_delay_min=minutes(t(g, "Avg")), max_delay_min=minutes(t(g, "Max"))))
        for g in dt.iter("Program"):
            out.append(dict(base, airport=t(g, "ARPT"), event_type="GROUND_STOP", reason=t(g, "Reason"),
                            end_time_text=t(g, "End_Time")))
        for d in dt.iter("Delay"):
            for ad in d.findall("Arrival_Departure"):
                out.append(dict(base, airport=t(d, "ARPT"), event_type=f"{ad.get('Type', '').upper()}_DELAY",
                                reason=t(d, "Reason"), min_delay_min=minutes(t(ad, "Min")),
                                max_delay_min=minutes(t(ad, "Max")), trend=t(ad, "Trend")))
        for a in dt.iter("Airport"):
            reason = t(a, "Reason") or ""
            out.append(dict(base, airport=t(a, "ARPT"), event_type="CLOSURE", reason=reason,
                            start_text=t(a, "Start"), reopen_text=t(a, "Reopen"),
                            # many "closures" are NOTAMs that only restrict general aviation
                            ga_only=bool(re.search(r"NON SKED TRANSIENT GA|GA ACFT|PPR", reason))))
        if not any(True for _ in dt.iter("ARPT")):  # unknown section shape: keep it, flagged
            out.append(dict(base, airport=None, event_type="UNPARSED", reason=ET.tostring(dt, "unicode")[:500]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=int, default=60)
    ap.add_argument("--max-polls", type=int, default=0)
    a = ap.parse_args()
    os.makedirs(LAND, exist_ok=True); os.makedirs(RAW, exist_ok=True)
    n = 0
    while True:
        snap = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            r = requests.get(URL, timeout=30)
            r.raise_for_status()
            stamp = snap.replace(":", "").replace("-", "")
            with gzip.open(os.path.join(RAW, f"{stamp}.xml.gz"), "wt") as f:
                f.write(r.text)
            ev = parse(r.text, snap)
            if not ev:  # nothing active: one heartbeat row, so the stream still clears airport_status
                ev = [dict(snapshot_ts=snap, airport=None, event_type="NONE", reason=None)]
            tmp = os.path.join(LAND, f".{stamp}.tmp")
            with open(tmp, "w") as f:
                f.write("\n".join(json.dumps(e) for e in ev) + ("\n" if ev else ""))
            os.rename(tmp, os.path.join(LAND, f"{stamp}.json"))  # atomic: Spark never sees half a file
            print(f"{snap} events={len(ev)}", flush=True)
        except Exception as e:
            print(f"{snap} ERROR {e}", flush=True)
        n += 1
        if a.max_polls and n >= a.max_polls:
            break
        time.sleep(a.interval)


if __name__ == "__main__":
    main()
