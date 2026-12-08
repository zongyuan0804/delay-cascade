# Recording script (target about 11 minutes, hard limit 15)

> 一次录完：幻灯片 1–16 → 切到演示（约 2 分钟）→ 幻灯片 18–19 → GitHub 仓库走一遍。
> 讲稿在 `final/speaker_notes.md`（也在 PPTX 备注里）。下面是演示和仓库部分的逐步操作。
> **安全：** 录屏时不要打开 `env.sh`，不要 `echo $MDB_URI`，不要打开 Atlas 的 Connect 对话框。

## Before you press record (10 minutes before)

1. Atlas → Network Access: this laptop's current IP is on the list (check with `curl -s https://api.ipify.org`).
2. Terminal tab 1, the poller (already running if `data/bronze/faa_poller.pid` points at a live process):
   ```bash
   source env.sh && nohup .venv/bin/python stream/faa_poller.py --interval 60 > data/bronze/faa_poller.log 2>&1 &
   ```
3. Terminal tab 2, the stream with live rescoring. Let it run for at least 5 batches so `flight_risk` is fresh:
   ```bash
   source env.sh && .venv/bin/python stream/faa_stream.py --score-every 5 2>&1 | tee data/bronze/faa_stream.log
   ```
4. Terminal tab 3, the dashboard. Open http://localhost:8501 in the browser, on the **Live now** tab:
   ```bash
   source env.sh && .venv/bin/streamlit run app/streamlit_app.py
   ```
5. Terminal tab 4, Claude Code in the project folder (`source env.sh && claude`). The first time, Claude Code asks
   whether to use the `mongodb` server from `.mcp.json`: choose to use it. Then run `/mcp` and check that `mongodb` is connected.
   (One-time fix done before: `sudo chown -R "$(id -un)":staff ~/.npm`, because root-owned files in the npm cache stopped `npx` from installing the server.)
6. Editor: open `queries/sql/q1_af_by_buffer_and_carrier_type.sql` and `queries/sql/q5_longest_cascades.sql`.
7. Browser tab: https://github.com/zongyuan0804/delay-cascade.
8. Close every other window, set the terminal font large (⌘+ twice), and turn on Do Not Disturb.

## Slides 1–16 (about 7.5 minutes)

Follow `final/speaker_notes.md`. On slide 10, say that two of these queries will run live in the demo.

## Demo, from slide 17 (about 2.5 minutes)

| # | Show | Say (short) |
|---|---|---|
| 1 | Terminal tab 2: the last few stream batch lines | "Every minute the FAA status feed lands in bronze. Spark Structured Streaming picks up the new file and upserts the airport state into Atlas. Every fifth batch it rescores tonight's flights." |
| 2 | Browser, **Live now**: map, FAA programs table, risk list | "Here are the airports under a ground delay program or ground stop right now. Below are the flights in the next three hours most likely to inherit a delay, scored by the live model." Point at the *scored at* time. |
| 3 | **Buffer planner**: pick SAN, then move "Minutes added" from 10 to 20 | "This is the what-if. DuckDB recomputes inherited delay over the Parquet files as I move the slider. Here is how many hours of inherited delay that removes, and per carrier." |
| 4 | Terminal tab 4 (Claude Code): ask *"Which airports have an active ground delay program or ground stop right now, and which of their flights in the next 3 hours have the highest risk?"* | "Claude answers through the MongoDB MCP server, which is read-only." When it answers, point at the MQL it ran. |
| 5 | Same tab: `.venv/bin/python analysis/mcp_checks.py` | "I don't trust the answer on its own. This script replays the same questions as MQL and checks they match." |
| 6 | Editor: `q1_...sql`, then terminal: `.venv/bin/python queries/run_all.py q1 q5` | "Two of the nine queries. Q1 uses a CTE and grouping sets over 236 million legs; Q5 uses window functions over each aircraft's day. Both finish in a second or two, because DuckDB reads only the columns and months it needs." |

> 第 4 步如果 Claude 回答慢，先讲第 5 步，回来再看答案。若当前没有任何 FAA 管制（晚上常见），就问
> *"What were the last 5 FAA events recorded, and what is the riskiest flight in flight_risk right now?"*

## Slides 18–19 (about 1 minute)

Follow the speaker notes, then switch to the browser.

## Repository walkthrough (about 1.5 minutes)

Click through in this order on GitHub:

1. **README.md**: the problem, the findings table, the architecture diagram, *How to run*.
2. **CLAUDE.md** and **skills.md**: "These are the rules the coding agent works under."
3. **.claude/skills/cloud-cost-guard/SKILL.md**: "serverless batches only, a 2-hour cap, ask before every submit."
4. **spark/build_legs.py**: scroll to the window function that builds rotations (`Window.partitionBy` ... `lag`).
5. **cloud/run_batch.sh**: "the same script submits every stage; only `--master` and the paths differ from local."
6. **queries/sql/**: "the nine queries"; **analysis/**: "every JSON the slides read".
7. End: "Thanks for watching."

## After recording

- Stop the stream (Ctrl-C in tab 2) and the poller: `kill $(cat data/bronze/faa_poller.pid)`.
- Upload the video to Canvas with the zip and the repo link.
