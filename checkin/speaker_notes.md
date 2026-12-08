# Speaker notes: Week 8 check-in (spoken version)

> 全文大约 1,150 个英文词，正常语速 8 分钟左右。
> 只有 5 分钟的话：第 4、7、8 页各说一句就翻；第 11 页只说 DCA 和 JFK。第 3 页（数据模型）不要压缩，这是评分重点。
> 发音：N150SY 读 "N one-fifty S-Y"；GHCNh 读 "G-H-C-N-H"；AF 读 "A-F" 或 "amplification factor"；DCA 可以直接说 "Reagan National"。
> 这个文件也是 PPTX 备注的来源：改完之后运行 `bash checkin/rebuild.sh`，备注会一起更新。以 ">" 开头的行不会写进 PPTX。

## Slide 1: Title
> ~30 秒

Hi everyone, I'm Mike. My project is called Delay Cascade.

The idea is simple: when one plane is late, how far does that delay travel through the rest of its day?

Here's where I am after three weeks. I rebuilt all of 2025, about seven million flight legs, into 1.8 million aircraft rotations in Spark. I checked my numbers against BTS's own delay causes, with a correlation of 0.84. I got the exact same answer from three different engines. And the live FAA feed is streaming into MongoDB Atlas.

## Slide 2: Where the project stands
> ~45 秒

My proposal had three questions.

Question one: where and when does delay spread? That one already has a real first answer: short turns pass delay on.

Question two: how much of it is weather? I have a first look.

Question three: which flights are at risk right now? The live pipeline is running, but the risk model is the next step.

Two things changed since the proposal. First, NOAA stopped updating its ISD weather data in August 2025, so I switched to the replacement, called GHCNh. Second, thanks to your feedback, I filter the weather down to the airport stations before I download anything. That took it from 34 gigabytes to 32 megabytes.

## Slide 3: Data model
> ~75 秒，重点页

This is the data model, and it's the slide I want to spend the most time on.

There are two fact tables at two different grains.

fact_leg is one row per scheduled flight leg. Spark adds the rotation fields with window functions: which aircraft it is, which leg of its day, the previous leg, how much slack the turn had, and how much of the delay was inherited versus created right here.

fact_cascade is one row per delay event: a root delay plus everything it causes downstream. My main metric, the amplification factor, is a ratio over cascades, so it needs its own grain.

dim_airport fixes two joins at once: the time zone, so I can turn local times into UTC, and the nearest weather station. dim_carrier maps airline codes, so I can match live aircraft callsigns.

And the storage split is simple: history goes in Parquet, and only live data, which changes shape, goes into Atlas.

## Slide 4: How the model answers each question
> ~30 秒，时间不够就一句带过

This table is my argument that the model is sufficient. Each question maps to one grain and one join path I already have.

Q1 is cascades, grouped by airport, hour and buffer. Q2 joins legs to weather on airport plus UTC hour. Q3 reads the live documents in Atlas. And the last row is my "ask it twice" check.

The one missing piece is a live schedule for Q3. I'll come back to that at the end.

## Slide 5: A real rotation
> ~60 秒

Let me show you what "inherited" means with a real plane. This is a SkyWest jet, tail N150SY, on December 2nd last year. It flies six legs that day.

Chicago to Tulsa leaves 50 minutes late, but its inbound flight was on time. So those 50 minutes are its own. That's the root.

In Tulsa, the turn has 17 minutes of slack. So 17 minutes get absorbed, and 35 carry over to the Denver flight. BTS itself says 38 minutes on that leg were caused by a late aircraft, so that's very close.

Then Denver to Jackson inherits 7 more, and after that the delay is gone.

So the amplification factor is 35 plus 7, over 50. That's 0.84. And each hop is capped, so a new delay never gets blamed on the root.

## Slide 6: Pipeline
> ~50 秒

Here's the pipeline. The top row is batch, the bottom row is live.

On the batch side, I download BTS month by month and keep only 27 of the 110 columns, so the big CSV never touches my disk. Spark builds the rotations and cascades: seven million legs in under four minutes on my laptop. It's the same code that will run on the cluster; only the master changes. Then I use DuckDB for analysis.

On the live side, a poller grabs the FAA airport status every minute. Spark Structured Streaming picks up those files, and foreachBatch upserts them into Atlas.

The last step, Claude over the MongoDB MCP server plus a dashboard, is next.

## Slide 7: Shape and quality
> ~35 秒，时间不够就只说 swaps

Some quick numbers. 2025 has seven million legs, 14 carriers, 352 airports, and about six thousand aircraft.

Real data is messy, so this table shows what I found and what I do about it. The biggest issue is aircraft swaps: about 2% of the time, a plane departs from an airport it never landed at. When that happens, I start a new rotation instead of linking the wrong legs.

And every timestamp is stored in both local time and UTC.

## Slide 8: What surprised me
> ~35 秒，时间不够可以跳过

A few things surprised me.

Most flights actually leave on time, 58%, but the tail is long.

A third of all turns have less than 15 minutes of slack, so there's very little room.

36% of delays happen on the plane's last flight of the day, so they can't spread at all.

And on the live side, a lot of the FAA "closures" only apply to small private planes, so I filter those out.

## Slide 9: Numbers checked
> ~45 秒

This is the check I trust most.

BTS asks airlines to report how many minutes were caused by a late aircraft. I never use that field. I compute inherited delay from the rotation, and then I compare.

Over 1.2 million legs, the correlation is 0.84, and my total is 98% of theirs.

On the right is "ask it twice": the average inherited delay at O'Hare in December, computed in Spark, in DuckDB, and in MongoDB. All three give exactly 9.4402.

## Slide 10: Result 1, turn buffer
> ~40 秒

Here's the first real result.

The x-axis is how much ground time the next flight has. When the turn is under 45 minutes, every minute of delay creates 0.66 more minutes downstream. When it's two hours or more, only 0.06.

So for planners, extra buffer matters a lot on short turns, and almost nothing after two hours.

Overall, the factor is 0.17. That's conservative on purpose.

## Slide 11: Result 2, hour and hub
> ~35 秒

Two more cuts.

On the left, by hour. Delays that start between 8 a.m. and 4 p.m. spread the most. After 7 p.m. they just die, because the plane is done for the day.

On the right, by hub. Reagan National in DC amplifies the most; it has short turns. JFK is near the bottom, with long turns.

And regional carriers amplify almost twice as much as the mainline airlines.

## Slide 12: Result 3, weather
> ~40 秒

Weather, a first look.

In a thunderstorm hour, 53% of departures start a delay, compared to 18% in calm weather. That's almost three times as many.

But here's the interesting part: once the delay starts, it spreads about the same as any other delay, 0.18 versus 0.17.

So weather starts delays, but the schedule decides how far they go.

Next, I'll add destination weather and all airports, and control for season.

## Slide 13: Live feed
> ~45 秒

Now the live side. Yesterday I ran the stream for about 17 hours, one poll a minute.

That's almost 700 snapshots, 674 micro-batches into Atlas, and 22 FAA programs at 13 airports: ground stops, delay programs, and closures.

In the middle is a real document from Atlas.

On the right is the trickiest live join. Aircraft callsigns use ICAO codes, like U-A-L, but BTS uses IATA codes, like U-A. The carrier table fixes that, and 63% of the planes in the air match. The rest are mostly foreign and cargo airlines, which BTS doesn't cover.

## Slide 14: Not working yet, and the plan
> ~60 秒

To finish, here's what's not working yet.

The biggest gap: there's no live schedule. BTS publishes about three months late, so tonight's flights aren't in it. My plan is to build an expected schedule from the latest season.

That also means I can't check live predictions against BTS before December. So instead, I'll backtest by replaying 2025 days as if they were live, and check against OpenSky.

The plan: next week, I run all 35 years on the cluster, about 230 million legs. Then weather for all airports. Then the risk model and Claude over MCP. And the dashboard in the last week.

Thanks! Happy to take questions.
