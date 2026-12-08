# Agent evaluation

**22 / 22 correct (100%)** with `gemini-3.5-flash-lite`, run 2026-12-08 01:06 UTC on 22 questions (including 2 the agent should decline).

A question passes when the agent's query returns the same values as a hand-written reference query on the same data. See `eval/questions.yaml`.

| Question | Result | Note | Time |
|---|---|---|---|
| Which city had the highest share of on-time arrivals in the last 7 days? | ✅ |  | 2.2s |
| What was the on-time percentage for each city over the last week? | ✅ |  | 2.1s |
| Compare train punctuality across the three cities this week. | ✅ |  | 1.8s |
| What are the 5 least punctual ranked bus routes in Adelaide this week? | ✅ |  | 1.8s |
| Which 3 ranked Sydney routes were the most punctual in the last 7 days? | ✅ |  | 4.9s |
| How many routes are ranked in Melbourne? | ✅ |  | 1.2s |
| Which 5 ranked Adelaide routes run early most often? | ✅ |  | 1.8s |
| At what hour of the day are Sydney buses typically latest on weekdays? | ✅ |  | 1.2s |
| What is the on-time rate of Melbourne trams on Sundays at 9am? | ✅ |  | 1.2s |
| How many arrivals were observed in Adelaide on each day, all modes together? | ✅ |  | 1.8s |
| Which live data feeds are not healthy right now? | ✅ |  | 2.1s |
| How many live feeds does the project collect from? | ✅ |  | 1.6s |
| Which feed had the highest average response time in the last 24 hours? | ✅ |  | 1.2s |
| Which city has the worst bad-day delay (90th percentile) across all modes this week? | ✅ |  | 1.8s |
| Which transport modes are covered in Sydney? | ✅ |  | 1.8s |
| What is the typical delay of Melbourne trains in the last 7 days? | ✅ |  | 2.4s |
| What percentage of Adelaide bus arrivals were more than 5 minutes late this week? | ✅ |  | 1.5s |
| Which 5 Sydney routes had the most trips reported cancelled in the last 35 days? | ✅ |  | 2.4s |
| For each feed, what share of observations had a known delay yesterday? | ✅ |  | 43.6s |
| In Adelaide, are buses more punctual on Saturdays or on weekdays? Give the on-time rate for each. | ✅ |  | 2.1s |
| How much does a bus ticket cost in Adelaide? | ✅ |  | 1.5s |
| How punctual are trains in Perth? | ✅ |  | 1.5s |
