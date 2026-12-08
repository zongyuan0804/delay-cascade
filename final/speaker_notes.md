# Speaker notes: final recording (about 10 minutes)

> 19 页，约 1,300 词，加上演示大约 10–11 分钟（老师要求约 10 分钟、不超过 15 分钟）。
> 时间分配：问题 + 方法（1–3）1.5 分钟；数据 + 架构（4–7）2.5 分钟；EDA + 查询（8–10）2 分钟；结论（11–16）2.5 分钟；演示（17）2 分钟；最后（18–19）1 分钟。
> 以 ">" 开头的行不会写进 PPTX 备注。改完运行 `bash final/rebuild.sh`。

## Slide 1: Title
> ~25 秒

Hi, I'm Mike. My project is Delay Cascade: how one late aircraft ripples through the U.S. flight network, and which flights it will hit next.

In one sentence: I rebuilt every U.S. flight since 1987, 236 million legs, into aircraft rotations on Dataproc Serverless, measured how far delay travels, trained a model to predict it, and scored tonight's flights live.

## Slide 2: The problem
> ~40 秒

Here's the problem. When a plane is late, the next flight on that same plane is often late too. Airlines themselves say late-arriving aircraft is the biggest single cause of delay, about 39% of delay minutes in 2025.

Who cares? Network planners, who decide how much ground time each turn gets, and ops control, who decide which flights to protect on a bad day.

Buffer is expensive, because a plane on the ground isn't making money. So a good answer tells planners where a minute of buffer actually stops a cascade. That's what I set out to find, with three questions.

## Slide 3: How I measure it
> ~40 秒

Here's the method on a real plane. SkyWest N150SY, December 2nd last year. Chicago to Tulsa left 50 minutes late, with an on-time inbound, so that's the root delay.

Tulsa had 17 minutes of slack, so 35 minutes carried over. BTS's own record says 38, which is close. Then 7 more carried to Jackson, and then it was absorbed.

So the amplification factor, AF, is 42 over 50, 0.84. Every leg in the data gets this split into inherited and own delay.

## Slide 4: Data sources
> ~40 秒

The data. The main source is BTS on-time performance: 236 million legs, 468 months, about 106 gigabytes of CSV as published. I keep only 27 of the 110 columns and convert each month straight to Parquet.

The hard parts: BTS's bulk folder has no 1990s files, so I got those years from the Harvard Dataverse copy and mapped them onto one schema. NOAA froze its old weather dataset, so I switched to GHCNh, and I only download the 30 hub stations.

And there are two live feeds: FAA airport status every minute, and OpenSky aircraft positions. So it's big data in both senses: history bigger than a laptop, and a live stream.

## Slide 5: Architecture
> ~40 秒

This is the architecture. On top is the batch lane. Sources land in bronze on Cloud Storage. Spark on Dataproc Serverless builds silver, the cleaned legs and weather, and gold, the cascades and the models. DuckDB runs the analysis queries over the Parquet.

On the bottom is the live lane. The FAA feed lands as files, Spark Structured Streaming upserts it into MongoDB Atlas and rescores flights every few minutes. Then Claude, through the MongoDB MCP server, and a Streamlit dashboard read from Atlas.

Each class tool has one job, outlined in blue.

## Slide 6: Layers and data model
> ~35 秒

Here are the layers in medallion terms. Bronze is the data exactly as downloaded, never edited. Silver has fact_leg, one row per scheduled flight, with the rotation fields Spark adds, plus hourly weather and the airport and carrier dimensions.

Gold has fact_cascade, one row per root delay plus everything it causes, about 27 million of them, plus the models and the expected schedule.

Only small, live, changing data goes into Atlas.

## Slide 7: Scale out
> ~40 秒

Why the cloud? The rotation rebuild has to sort every leg of every aircraft by time. That's a full shuffle of 236 million rows, more than my laptop's memory.

On Dataproc Serverless it took 44 minutes on 24 cores, and cost about a dollar. And there's no cluster to forget: in October a cluster I forgot cost me 77 dollars, so now every batch releases its workers and has a two-hour cap.

The key check: the ORD number is 9.4438 on my laptop with one year, and exactly the same in the cloud with all 39 years.

## Slide 8: EDA over the years
> ~35 秒

Some EDA across 39 years. Volume is between five and seven million legs a year, with the COVID dip.

The missing values shaped the design. Tail numbers only start in 1995, so rotations start there. BTS's delay causes only start in 2003, so that's where validation starts. And 2001's tail numbers arrive garbled by a source encoding problem, but each garbled code is still one aircraft, so I keep them.

## Slide 9: Distributions and outliers
> ~30 秒

The distributions. Most flights leave on time, but there's a long tail. There are almost 97,000 delays over ten hours. I keep them, because AF is a ratio of sums, so one extreme flight can't blow up the average.

Two surprises: about a third of root delays happen on the plane's last flight of the day, so they can't spread. And the longest chains in history are Hawaii inter-island hops, 15 legs in one day.

## Slide 10: Queries and checks
> ~45 秒

These are the nine queries in the repo: joins across sources, grouping sets, window functions, a what-if, and the quality profile. Each one runs in seconds in DuckDB, because Parquet lets it read only the columns it needs.

The most important check is on the right. I never use BTS's late-aircraft field to compute inherited delay. I compute my own and then compare. The correlation is between 0.81 and 0.94 every year since 2003.

And the "ask it twice" number agrees in Spark local, Spark cloud, DuckDB and MongoDB.

## Slide 11: Finding 1, buffer
> ~30 秒

Finding one. When the next turn is under 45 minutes, every minute of delay creates 0.63 more minutes downstream. At two hours or more, only 0.04.

So the curve is steep below an hour and flat after two. Buffer matters a lot on short turns, and almost nothing on long ones. Same shape for every type of airline.

## Slide 12: Finding 2, the trend
> ~35 秒

Finding two, the 30-year view. From 1995 to 2007, airlines squeezed their schedules: tight turns went from 23% to 43%, and AF went from 0.17 to 0.24.

Then from 2014 to 2019 they padded turns by about nine minutes, and AF fell.

Since COVID, turns are long and AF is low, but look at the right end: tight turns and AF are both creeping back up.

## Slide 13: Finding 3, hubs
> ~25 秒

Finding three: where delay spreads is mostly about how the hub is scheduled. Dallas Love, Midway and Phoenix, short-haul quick turns, amplify the most. Miami and JFK, with long turns, amplify the least.

## Slide 14: Finding 4, weather
> ~30 秒

Finding four, weather. In a thunderstorm hour, 45% of departures start a delay, compared to 15% in calm weather. That's three times as many.

But once a delay starts, it spreads about the same either way, 0.20 versus 0.19. So weather is the trigger, but the schedule is the amplifier. And planners can change the schedule.

## Slide 15: Risk model
> ~40 秒

The model, in Spark MLlib. I predict whether a leg will inherit 15 minutes or more, training on 2022 to 2024 and testing on 2025 and 2026, so nothing from the future leaks in.

The plan model uses the schedule and the weather at the origin, which a forecast can stand in for ahead of time. It gets an AUC of 0.73, against 0.64 for a slack-only rule. The riskiest tenth of turns inherit 29% of the time, the safest about 1%.

The live model adds the inbound's delay, and that one feature dominates. It's useful, but the honest finding is that a simple rule is almost as good.

## Slide 16: Conclusions
> ~40 秒

So, the answers. Q1: delay spreads on short turns, at quick-turn hubs, and in the middle of the day, and tighter schedules raise it. Q2: weather triples how often delays start, but doesn't change how far they spread. Q3: the live system ranks the next few hours of flights by risk.

My recommendation to planners: add buffer only to turns under an hour, starting at hubs like San Diego and Fort Lauderdale where a buffer minute removes the most delay, and take it back from turns over two hours.

## Slide 17: Demo
> ~2 分钟：播放 final/demo_clips/demo_all.mp4，按 final/recording_script.md 的表格配音

Now let me show you the live system. Every minute the FAA status feed lands in bronze, Spark Structured Streaming upserts the airport state into Atlas, and every fifth batch rescores the next three hours of flights. The dashboard shows the hubs and the flights most likely to inherit a delay. The buffer planner is the what-if: DuckDB recomputes inherited delay as I move the slider. Claude answers a live question through the read-only MongoDB MCP server, and a script replays the same question as MQL to check it. Last, two of the nine queries run live over 236 million legs.

## Slide 18: How I built it, and limits
> ~35 秒

I built this with Claude Code as a coding agent, but a controlled one. CLAUDE.md sets the rules for every session, and five skills cover running the pipeline, cloud cost, verifying numbers, MCP queries and the deck. Every plan was approved before work started, and the checks caught real bugs along the way.

The limits: there's no live schedule, because BTS is three months behind, so I use an expected schedule. Live scores can't be graded until BTS publishes. And the streaming job runs on my laptop, while everything else is in the cloud.

## Slide 19: Repository
> ~30 秒，然后切到 GitHub 过一遍仓库

Finally, the repo. Ingest, Spark, cloud scripts, streaming, the queries, analysis, the app, and the agent files. The README explains how to run all of it. There are no secrets in the repo.

Let me show it quickly: the README, the agent rules in CLAUDE.md and skills.md, the cost-guard skill, the window function that rebuilds rotations, the one script that submits every cloud stage, and the nine queries. Thanks for watching!
