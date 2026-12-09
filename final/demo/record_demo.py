"""Record the demo clips unattended (no screen-recording permission needed), silent, 1920x1080 MP4.

    source env.sh && .venv/bin/python final/demo/record_demo.py [--at 09:00] [--only live,planner] [--short]

Browser clips: a headless Chromium (Playwright) records its own video of the real dashboard / GitHub.
Terminal clips: the real commands run, their output is captured with timestamps, then replayed in
final/demo/term_player.html and recorded the same way (long idle waits shortened to a few seconds, like asciinema).
Writes final/demo_clips/<n>_<name>.mp4, demo_all.mp4 (clips 1-5), clips.json and the deck screenshots.
"""
import argparse
import datetime as dt
import glob
import json
import os
import shutil
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "final", "demo_clips")
SHOTS = os.path.join(ROOT, "final", "shots")
PY = os.path.join(ROOT, ".venv", "bin", "python")
QPY = f'"{PY}"'  # quoted for bash -c: the project path has spaces
DASH = "http://localhost:8501"
REPO = "https://github.com/zongyuan0804/delay-cascade"
try:
    import imageio_ffmpeg; FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()  # bundled ffmpeg with libx264
except ImportError:
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
W, H = 1920, 1080

ap = argparse.ArgumentParser()
ap.add_argument("--at", help="local time HH:MM to start (waits until then)")
ap.add_argument("--only", default="", help="comma list of clip names")
ap.add_argument("--short", action="store_true", help="quick dry run")
a = ap.parse_args()
os.makedirs(OUT, exist_ok=True); os.makedirs(SHOTS, exist_ok=True)
log = open(os.path.join(OUT, "record.log"), "a")


def say(*m):
    line = f"{dt.datetime.now():%H:%M:%S} " + " ".join(str(x) for x in m)
    print(line, flush=True); log.write(line + "\n"); log.flush()


if a.at:
    h, m = map(int, a.at.split(":"))
    start = dt.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)
    if start < dt.datetime.now():
        start += dt.timedelta(days=1)
    say("waiting until", start)
    while dt.datetime.now() < start:
        time.sleep(30)

env = dict(os.environ, PYTHONUNBUFFERED="1")


# ---------------------------------------------------------------- preflight: everything live and fresh
def alive(pidfile):
    try:
        os.kill(int(open(pidfile).read()), 0); return True
    except Exception:
        return False


def start_bg(args, logname, pidfile):
    with open(os.path.join(ROOT, "data", "bronze", logname), "a") as f:
        p = subprocess.Popen(args, cwd=ROOT, env=env, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
    open(pidfile, "w").write(str(p.pid))
    say("started", " ".join(args[1:2]), p.pid)


poller_pid, stream_pid = (os.path.join(ROOT, "data", "bronze", f) for f in ("faa_poller.pid", "faa_stream.pid"))
if not alive(poller_pid):
    start_bg([PY, "stream/faa_poller.py", "--interval", "60"], "faa_poller.log", poller_pid)
if not alive(stream_pid):
    start_bg([PY, "stream/faa_stream.py", "--score-every", "5"], "faa_stream.log", stream_pid)
try:
    import urllib.request; urllib.request.urlopen(DASH, timeout=10)
except Exception:
    subprocess.Popen([os.path.join(ROOT, ".venv/bin/streamlit"), "run", "app/streamlit_app.py", "--server.port", "8501",
                      "--server.headless", "true"], cwd=ROOT, env=env, stdout=open(os.path.join(ROOT, "data/streamlit.log"), "a"),
                     stderr=subprocess.STDOUT, start_new_session=True)
    say("started streamlit"); time.sleep(15)
say("rescoring flight_risk against the live FAA state")
subprocess.run([PY, "stream/live_scoring.py", "--hours", "3"], cwd=ROOT, env=env, stdout=log, stderr=subprocess.DEVNULL)

# ---------------------------------------------------------------- terminal capture
def capture(steps, maxwait=2.5):
    """steps: list of shell commands (shown typed) or ("clear",). Returns a cast with real output timing."""
    cast, t0 = [], time.time()
    for s in steps:
        if s == "clear":
            cast.append(dict(type="clear", t=time.time() - t0)); continue
        cmd, shown = (s if isinstance(s, tuple) else (s, s))
        cast.append(dict(type="cmd", text=shown, t=time.time() - t0, maxwait=1.0))
        p = subprocess.Popen(["bash", "-c", cmd], cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        for line in p.stdout:
            line = line.rstrip("\n")
            if "WARN" in line or "log4j" in line or "setLogLevel" in line or "[Stage" in line:
                continue
            cast.append(dict(type="out", text=line, t=time.time() - t0, maxwait=maxwait))
        p.wait()
    return cast


# ---------------------------------------------------------------- browser recording
from playwright.sync_api import sync_playwright  # noqa: E402

clips = []


def to_mp4(webm, name, n):
    mp4 = os.path.join(OUT, f"{n}_{name}.mp4")
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", webm, "-vf", f"scale={W}:{H}:flags=lanczos,fps=30",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", "-an", mp4], check=True)
    os.remove(webm)
    import re
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", subprocess.run([FFMPEG, "-i", mp4], capture_output=True, text=True).stderr)
    secs = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0
    return mp4, round(secs, 1)


def record(pw, n, name, fn, what):
    if a.only and name not in a.only.split(","):
        return
    say("recording", n, name)
    tmp = os.path.join(OUT, "_tmp"); os.makedirs(tmp, exist_ok=True)
    b = pw.chromium.launch()
    ctx = b.new_context(viewport={"width": W, "height": H}, record_video_dir=tmp, record_video_size={"width": W, "height": H},
                        color_scheme="light")
    pg = ctx.new_page()
    try:
        fn(pg)
    except Exception as e:
        say("clip failed:", name, repr(e)[:300])
    webm = pg.video.path()
    ctx.close(); b.close()
    mp4, secs = to_mp4(webm, name, n)
    clips.append(dict(n=n, name=name, file=os.path.relpath(mp4, ROOT), seconds=secs, shows=what))
    say("  ->", os.path.relpath(mp4, ROOT), secs, "s")


def term(cast, title):
    def fn(pg):
        pg.goto("file://" + os.path.join(ROOT, "final", "demo", "term_player.html"))
        pg.wait_for_timeout(800)
        pg.evaluate("([c, t]) => play(c, t)", [cast, title])
        pg.wait_for_function("window.done === true", timeout=600000)
    return fn


def slow_scroll(pg, dy, steps=30, pause=60):
    for _ in range(steps):
        pg.mouse.wheel(0, dy / steps); pg.wait_for_timeout(pause)


def live(pg):
    pg.goto(DASH); pg.get_by_text("Airports with FAA programs now").wait_for(timeout=90000)
    pg.wait_for_timeout(6000)
    pg.mouse.move(30, H / 2)  # left margin: a wheel over the map would zoom it instead of scrolling the page
    slow_scroll(pg, 650, 40, 70); pg.wait_for_timeout(4000)
    slow_scroll(pg, 500, 30, 70); pg.wait_for_timeout(6000)
    slow_scroll(pg, -1150, 30, 40); pg.wait_for_timeout(2000)


def planner(pg):
    pg.goto(DASH); pg.get_by_text("Airports with FAA programs now").wait_for(timeout=90000)
    pg.wait_for_timeout(2500)
    pg.get_by_role("tab", name="Buffer planner").click()
    pg.get_by_text("Turns affected (2025)").wait_for(timeout=90000); pg.wait_for_timeout(4000)
    sl = pg.get_by_role("slider").first
    sl.focus()
    for _ in range(2):
        pg.keyboard.press("ArrowRight"); pg.wait_for_timeout(5000)
    pg.mouse.move(W / 2, H / 2); slow_scroll(pg, 450, 30, 60); pg.wait_for_timeout(5000)


def github(pg):
    stops = [("", 900), ("blob/main/CLAUDE.md", 700), ("blob/main/skills.md", 600),
             ("blob/main/.claude/skills/cloud-cost-guard/SKILL.md", 400), ("blob/main/spark/build_legs.py", 0),
             ("blob/main/cloud/run_batch.sh", 400), ("tree/main/queries/sql", 0)]
    for path, scroll in stops[: 2 if a.short else None]:
        pg.goto(f"{REPO}/{path}"); pg.wait_for_timeout(3500)
        if path.endswith("build_legs.py"):
            loc = pg.get_by_text("Window", exact=False).first
            try:
                loc.scroll_into_view_if_needed(timeout=5000)
            except Exception:
                slow_scroll(pg, 1400, 40, 50)
            pg.wait_for_timeout(5000)
        elif scroll:
            pg.mouse.move(W / 2, H / 2); slow_scroll(pg, scroll, 35, 70); pg.wait_for_timeout(3500)


Q1 = "Which airports have airline-relevant FAA programs right now, and which flights in the next 3 hours are most likely to inherit a delay because of them?"
SRC = "source env.sh >/dev/null 2>&1; export MDB_URI MDB_DB; "
with sync_playwright() as pw:
    want = lambda n: not a.only or n in a.only.split(",")
    say("capturing terminal: stream")
    c1 = [] if not want("stream") else capture([(SRC + f"{QPY} final/demo/watch_stream.py {20 if a.short else 150}", "python final/demo/watch_stream.py")], maxwait=4)
    record(pw, 1, "stream", term(c1, "live lane — FAA → Spark Structured Streaming → Atlas"),
           "FAA polls land in bronze; each Structured Streaming batch upserts Atlas; every 5th batch rescores flight_risk")
    record(pw, 2, "live", live, "Streamlit Live now: FAA programs on the hub map, flights most likely to inherit a delay")
    record(pw, 3, "planner", planner, "Buffer planner: +10 -> +20 minutes on short turns at the top hub, DuckDB what-if")
    say("capturing terminal: claude + mcp")
    c4 = json.load(open(os.path.join(OUT, "claude_mcp_cast.json"))) if not (want("claude_mcp") or not os.path.exists(os.path.join(OUT, "claude_mcp_cast.json"))) else capture([(SRC + f'{QPY} final/demo/ask_claude.py "{Q1}"', f'python final/demo/ask_claude.py "{Q1}"'),
                  (SRC + f"{QPY} analysis/mcp_checks.py", "python analysis/mcp_checks.py   # replay the questions as MQL")], maxwait=3)
    if want("claude_mcp"):
        json.dump(c4, open(os.path.join(OUT, "claude_mcp_cast.json"), "w"), indent=1)
    record(pw, 4, "claude_mcp", term(c4, "Claude over the MongoDB MCP server (read-only)"),
           "Claude answers a live question through the MongoDB MCP server; mcp_checks.py replays it as MQL")
    say("capturing terminal: queries")
    c5 = [] if not want("queries") else capture(["sed -n '1,18p' queries/sql/q1_af_by_buffer_and_carrier_type.sql",
                  (f"{QPY} queries/run_all.py q1 q5", "python queries/run_all.py q1 q5")], maxwait=2)
    record(pw, 5, "queries", term(c5, "DuckDB over 236M legs of Parquet"), "q1 (CTE + grouping sets) and q5 (window functions) run live")
    record(pw, 6, "github", github, "Repository walkthrough: README, CLAUDE.md, skills.md, a skill, build_legs.py, run_batch.sh, queries")

    # deck screenshots: live dashboard, and the Claude answer as the terminal shows it
    if not a.only or "shots" in a.only:
        b = pw.chromium.launch(); pg = b.new_page(viewport={"width": 1500, "height": 1080}, device_scale_factor=2)
        pg.goto(DASH); pg.get_by_text("Airports with FAA programs now").wait_for(timeout=90000); pg.wait_for_timeout(7000)
        pg.screenshot(path=os.path.join(SHOTS, "dashboard_live.png"))
        pg.goto("file://" + os.path.join(ROOT, "final", "demo", "term_player.html"))
        pg.evaluate("([c, t]) => play(c.map((e) => ({...e, t: 0})), t)", [c4[: next((i for i, e in enumerate(c4[1:], 1) if e["type"] == "cmd"), len(c4))],
                                                                          "Claude over the MongoDB MCP server (read-only)"])
        pg.wait_for_function("window.done === true", timeout=120000)
        pg.screenshot(path=os.path.join(SHOTS, "mcp_answer.png")); b.close()
        say("screenshots -> final/shots/")

old = json.load(open(os.path.join(OUT, "clips.json"))) if os.path.exists(os.path.join(OUT, "clips.json")) else {}
keep = {c["name"]: c for c in old.get("clips", [])}
keep.update({c["name"]: c for c in clips})

# ---------------------------------------------------------------- one demo video for slide 10 (clips 1-5)
parts = [os.path.join(ROOT, c["file"]) for c in sorted(keep.values(), key=lambda c: c["n"])
         if c["n"] <= 5 and os.path.exists(os.path.join(ROOT, c["file"]))]
if len(parts) > 1:
    lst = os.path.join(OUT, "_list.txt")
    open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy",
                    os.path.join(OUT, "demo_all.mp4")], check=True)
    os.remove(lst)
json.dump(dict(recorded_at=dt.datetime.now(dt.timezone.utc).isoformat(), clips=sorted(keep.values(), key=lambda c: c["n"])),
          open(os.path.join(OUT, "clips.json"), "w"), indent=1)
shutil.rmtree(os.path.join(OUT, "_tmp"), ignore_errors=True)
say("done:", len(clips), "clips")
