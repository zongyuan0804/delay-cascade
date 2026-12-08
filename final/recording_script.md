# Recording script (target about 11 minutes, hard limit 15)

> 演示部分已经录好了（`final/demo_clips/`，没有声音，1080p）。你只需要：放幻灯片、讲话，到第 17 页播放演示视频并配音，
> 最后播放 GitHub 视频。讲稿在 `final/speaker_notes.md`（也在 PPTX 备注里）。
> **安全：** 录屏时不要打开 `env.sh`，不要 `echo $MDB_URI`，不要打开 Atlas 的 Connect 对话框。视频里没有任何密钥。

## The clips

| File | Length | What it shows |
|---|---|---|
| `demo_all.mp4` | clips 1–5 joined | the whole live demo, play it on slide 17 |
| `1_stream.mp4` | ~30 s | FAA polls land in bronze; each Structured Streaming batch upserts Atlas; every 5th batch rescores `flight_risk` |
| `2_live.mp4` | ~30 s | Streamlit **Live now**: hub map, FAA programs, flights most likely to inherit a delay |
| `3_planner.mp4` | ~24 s | **Buffer planner**: SAN, "Minutes added" 10 → 20, DuckDB what-if |
| `4_claude_mcp.mp4` | ~29 s | Claude answers through the MongoDB MCP server; `mcp_checks.py` replays it as MQL |
| `5_queries.mp4` | ~10 s | q1 (CTE + grouping sets) and q5 (window functions) run live |
| `6_github.mp4` | ~73 s | repo walkthrough: README, CLAUDE.md, skills.md, a skill, build_legs.py, run_batch.sh, queries |

Exact lengths and the recording time are in `final/demo_clips/clips.json`. To record a clip again:
`source env.sh && .venv/bin/python final/demo/record_demo.py --only live,planner` (names: stream, live, planner,
claude_mcp, queries, github, shots). The poller, stream and dashboard must be running; the script restarts them if not.

## How to record (Keynote)

1. Open `final/Delay_Cascade_Final_video.key` in Keynote (slide 17 plays `demo_all.mp4`, slide 20 plays `6_github.mp4`).
   It is `Delay_Cascade_Final_video.pptx` saved by Keynote; rebuild it with `DECK_VIDEO=1 node final/build_deck.js`.
2. Play ▸ Record Slideshow. Allow the microphone the first time. Talk through each slide; click to move on.
   On a video slide, click the video to start it and talk over it. Pause recording at any time and resume.
3. File ▸ Export To ▸ Movie, "Slideshow Recording", 1080p.

(Or record the screen with QuickTime ▸ New Screen Recording while you present; play the mp4 files full screen at slide 17.)

## Slides 1–16 (about 7.5 minutes)

Follow `final/speaker_notes.md`. On slide 10, say that two of these queries will run live in the demo.

## Demo, slide 17 (about 2 minutes, over `demo_all.mp4`)

| Clip | Say (short) |
|---|---|
| 1 stream | "Every minute the FAA status feed lands in bronze. Spark Structured Streaming picks up the new file and upserts the airport state into Atlas. Every fifth batch it rescores the next three hours of flights." |
| 2 live | "This is the dashboard. The map shows the hubs, sized by how much a delay starting there amplifies; orange means an airline-relevant FAA program right now. Below are the flights most likely to inherit a delay, with the reason: mostly tight turns." Point at the *scored at* time. If the FAA is quiet, say so: the risks are low because nothing is disrupted. |
| 3 planner | "This is the what-if. DuckDB recomputes inherited delay over the Parquet files as I move the slider from 10 to 20 minutes: here is how much inherited delay that removes at SAN, and for which carriers." |
| 4 claude_mcp | "Claude answers a live question through the MongoDB MCP server, which is read-only. You can see the queries it ran. I don't trust the answer on its own: `mcp_checks.py` replays the same questions as MQL." |
| 5 queries | "Two of the nine queries: Q1 with a CTE and grouping sets over 236 million legs, Q5 with window functions over each aircraft's day. Each finishes in a second or two." |

Pause the video if you need more time on a clip.

## Slides 18–19 (about 1 minute)

Follow the speaker notes.

## Repository walkthrough (about 1.2 minutes, over `6_github.mp4`)

1. **README.md**: "the problem, the findings table, the architecture and how to run it."
2. **CLAUDE.md** and **skills.md**: "the rules the coding agent works under."
3. **cloud-cost-guard/SKILL.md**: "serverless batches only, a 2-hour cap, ask before every submit."
4. **spark/build_legs.py**: "the window function that rebuilds each aircraft's rotation."
5. **cloud/run_batch.sh**: "one script submits every stage; only `--master` and the paths differ from local."
6. **queries/sql/**: "the nine queries." End: "Thanks for watching."

## After recording

- Stop the stream and the poller: `kill $(cat data/bronze/faa_stream.pid) $(cat data/bronze/faa_poller.pid)`.
- Upload the video to Canvas with the zip and the repo link.
