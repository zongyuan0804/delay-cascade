# Speaker notes: final recording (about 10 minutes)

> 12 页，口语版。第 10 页（demo，1 分 53 秒）和第 11 页（GitHub，1 分 13 秒）是边放视频边讲。
> 每页大约：1 页 15 秒；2 页 45 秒；3 页 40 秒；4–6 页各 30 秒；7–8 页各 35 秒；9 页 25 秒；10 页 2 分钟；11 页 1 分 15 秒；12 页 40 秒。
> 最后一页是结论，按 Canvas 要求以结论收尾。以 ">" 开头的行不会写进 PPTX 备注。改完运行 `bash final/rebuild.sh`。

## Slide 1: Title
> ~15 秒

Hi, I'm Mike, and my project is called Delay Cascade. It's about what happens when one plane is late, and how that delay spreads to the next flights. I used every U.S. flight since 1987, that's 236 million flights, and I ran it all in the cloud.

## Slide 2: The problem, and how I measure it
> ~45 秒

So here's the problem. If a plane shows up late, its next flight usually leaves late too. Airlines say this is the number one cause of delay. It's about 39% of all delay minutes in 2025.

The fix is to add more time on the ground between flights. But that costs money. So the real question is: where does that extra time actually help?

Here's how I measure it, with a real plane. This flight from Chicago to Tulsa left 50 minutes late. That's where the delay starts. In Tulsa it had 17 minutes to spare, so 35 minutes got passed on. Then 7 more got passed on to Jackson. So 50 minutes at the start caused 42 more later. I call that ratio the amplification factor, or AF. Here it's 0.84.

## Slide 3: Data and scale
> ~40 秒

Now the data. The main source is the government's on-time data, called BTS. It's 236 million flights over 39 years, about 106 gigabytes. The 1990s files were missing, so I got those years from a Harvard copy. I also added hourly weather for 30 major airports, and two live feeds: FAA airport status, and live plane positions.

This is too big for my laptop. So I ran it on Google Cloud with Dataproc Serverless. The full run took 44 minutes and cost about a dollar. And I got the exact same answer on my laptop and in the cloud.

## Slide 4: Architecture
> ~30 秒

Here's how it fits together. The top row is the batch part. Raw data goes into bronze. Spark cleans it into silver. Then it builds the results and the models in gold. DuckDB runs my queries on top.

The bottom row is the live part. Every minute I grab the FAA status. Spark Streaming writes it into MongoDB Atlas, and it re-scores the upcoming flights. Then a dashboard, and Claude, read from Atlas.

## Slide 5: EDA
> ~30 秒

Some quick data exploration. It's about five to seven million flights a year, with a big drop during COVID.

The missing data changed my plan. Plane numbers only start in 1995, so that's where my analysis starts. A few flights are delayed more than ten hours. I kept them, they don't throw off the results. And one surprise: about a third of delays happen on the plane's last flight of the day, so they can't spread anywhere.

## Slide 6: Queries and checks
> ~30 秒

I wrote nine queries in DuckDB, and each one runs in a few seconds. Two of them run live in the demo.

The big question is: can I trust my numbers? So I checked them against BTS's own delay data. They match well every year, with a correlation between 0.81 and 0.94. And I asked the same question four different ways, and got the same answer every time.

## Slide 7: Findings 1 and 2
> ~35 秒

Now the findings. Number one: when the next flight leaves in under 45 minutes, each minute of delay causes 0.63 more minutes later on. With two hours or more, it's only 0.04. So extra time really helps on short turns. On long turns, it barely does anything.

Number two: from 1995 to 2007, airlines kept cutting ground time, and delays spread more. Later they added time back, and it got better. But since COVID, it's slowly getting worse again.

## Slide 8: Findings 3 and 4
> ~35 秒

Number three: it depends a lot on the airport. Airports with quick, short flights, like Dallas Love, Midway and Phoenix, spread delay the most. Miami and JFK spread it the least.

Number four: weather. In a thunderstorm, 45% of flights start a delay, compared to 15% in calm weather. But once a delay starts, it spreads about the same either way. So weather starts the delay, but the schedule decides how far it goes. And the schedule is something airlines can change.

## Slide 9: Risk model
> ~25 秒

I also built a model with Spark to predict which flights will pick up a delay. I trained it on 2022 to 2024 and tested it on 2025 and 2026. It scores 0.73 AUC, which beats a simple rule at 0.64. And once you know how late the incoming plane is, that one number tells you almost everything.

## Slide 10: Demo
> ~2 分钟：点视频开始播放（1 分 53 秒），方括号是视频里的时间；跟不上就按 K 暂停

[0:00] OK, let's look at the live system. Every minute, it saves the FAA airport status. Spark picks up each new file and updates the database. And every few minutes, it re-scores the next three hours of flights.

[0:27] This is the dashboard. I recorded it while Seattle had a delay from low clouds, so Seattle shows up orange. The riskiest flight here is a Southwest flight from Long Beach to Phoenix. Its plane is coming from Seattle with only seven minutes to spare.

[0:54] This is the planner. I pick San Diego and add 10, then 20 extra minutes on short turns. It shows how much delay that saves, and for which airlines.

[1:19] Here I ask Claude a question in plain English. It looks up the answer in the live database. Then I double-check it with my own query, and the numbers match.

[1:43] And here are two of my queries running live, on all 236 million flights.

## Slide 11: Repository, and how I built it
> ~1 分 15 秒：点视频开始播放（73 秒），画面切到哪个文件就讲哪句

[README] Here's my GitHub repo. The README explains the project and how to run it. And there are no passwords or keys in here.

[CLAUDE.md, skills.md] I built this with Claude Code as my coding assistant. These files are the rules it had to follow, like never typing a number by hand, and always asking me before spending money in the cloud.

[cloud-cost-guard] This one is about cloud cost. Every cloud job shuts itself down after two hours at most.

[build_legs.py] This is the main Spark code. It lines up each plane's flights in order.

[run_batch.sh] This one script sends every job to the cloud. [queries] And here are my nine queries.

## Slide 12: Conclusions
> ~40 秒，最后一页

So, to wrap up. Delay spreads the most on short turns, and at airports with quick turns. Weather starts more delays, but it doesn't make them spread further. And the live system shows which flights are most at risk right now.

My advice to airlines: add extra time only where the ground time is under an hour. Start with airports like San Diego and Fort Lauderdale, where it helps the most. And take time away from turns over two hours, where it does almost nothing.

One limit: the government data is about three months behind, so for live flights I use a typical schedule. That's it. Thanks for watching!
