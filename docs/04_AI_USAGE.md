# AI usage

## Tools I used

- **Claude Code (Claude Opus 5.5) in VS Code:** read the brief, profiled the data, wrote the backend, engine, tests, frontend and first drafts of these docs. The full session is exported in `05_ai_transcripts/`.
- [FILL IN any other tools you used, e.g. ChatGPT for a second opinion, or "none"]

## My most important prompts (copied exactly) and what came back

1. `please read the requirements of the project i need to create and make a plan to create the project`
   → A plan: a probabilistic score (expected share of planned value built), supplier delay from history, a chase list ranked by value, back-test at 1 Nov, and a 7-day schedule.
2. `i need to complete it in 24 hrs what all should i uplaod so as to make it completed full furnished keeping all requiremnets in mind and aslo the marks so as to standout and score high than other and get shortlisted`
   → A checklist of every file to submit mapped to the marking scheme, and an hour-by-hour plan that put the score engine, back-test, tests and the bonus inbox first.
3. `create it inside desktop / frist name : Shreeya / last name :- Kumari / track is full_stack and yes i have docker`
   → It built the app. It also found that Docker was **not** actually installed (a dangling link), so it added a no-Docker start script and tested the Postgres path against a local Postgres instead.
4. `see the requirements of the project that needs to be submitted and match the requirements that need to be done gaps and score whether it is a strong assignemnt that can standout`
   → A requirement-by-requirement gap table and a points estimate. It found that the transcript folder was empty, the video was missing, `[FILL IN]`s were left, the repo name didn't match, and Docker was untested.
5. `means everyhting that needs to be done on backend side is right the readniss score and all the functionaliyt`
   → Instead of just saying yes, it ran the API and checked that totals agree at every level, that no line had an impossible value, and that what-if matched the chase list. That found the two problems in items 7 and 8 below.
6. `yes fix the issues i will install docker meanwhile make the project worth of getting shortlisted`
   → Fixed both, added 2 tests (25 now), fixed a clipped chart label and an Inbox total that looked inconsistent.

## Times the AI was wrong, and how it was caught

Every one of these was caught by a check, not by trusting the output:

1. **"Duplicate" build rows.** The first data profile flagged 44 rows in `production_actuals` as duplicates (extra copies in 29 groups of identical rows, 73 rows in all). Before deleting them, they were checked against order quantities: with them kept, built never exceeds what the customer ordered. They are catch-up builds. Deleting them would have hidden 2,460 November units.
2. **First back-test said 0% for November** (actual 50%). Free-stock parts (screws, labels) had been modelled as a finite pool. The data shows they have no POs and are refilled weekly, so they never limit a build.
3. **Still 26% vs 50%.** Tracing one line (SO-128) showed parts received and passed on 22 Oct, but the stock snapshot had no row. The AI had trusted the snapshot. Rebuilding stock from receipts minus builds matched the snapshot on 2,433 of 2,434 rows and fixed the gap (→ 41%).
4. **Its own rejection logic created false shortages.** It shrank every PO by the average 1.5% rejection, so a PO for exactly 3,700 could never cover a need of 3,700. Caught by reading the worst-predicted lines one by one.
5. **Numbers didn't agree on screen.** The first month view showed "Built ₹2.2 Cr" in one tile and "Already built ₹3.03 Cr" in the header (fully-built lines vs built value). Caught from a screenshot; the split was redefined so the four tiles add up exactly to the plan, and a test now checks it.
6. **Overclaiming in its own docs.** The first parameter write-up said approvals are "treated as stuck past 95% of history"; the code actually uses "fewer than 5 longer past waits". The doc was corrected to match the code.
7. **Chase list showed "–" for 40 of 100 actions.** To save time, the code worked out "value brought back" only for the top 60 actions. Rows 61–100 had no figure, showed "+0.0 pts", and were wrongly tagged "also needs other parts". Caught by checking every API field for missing values during the final review. Timing showed that doing all of them costs ~0.1 s, so now every action is re-simulated, and a test checks that none is missing.
8. **Line counts on the month screen overlapped.** The "Built" tile counted lines with *any* build (34), while the other tiles counted lines still open. 12 part-built lines were in both, so the tile counts added up to 243, not 235. The tile now says "22 lines done, 12 part-built", and a test checks that the line counts add up.

## Roughly how much was AI-written vs written or heavily edited by me

[FILL IN honestly, e.g. "About 90% of the code and the first drafts of the docs were AI-written. I directed the scope, reviewed every screen, checked the numbers against the data and edited the docs."]

## What I would prompt differently next time

[FILL IN in your own words. Suggestions: ask for the back-test and a hindsight check *before* building any UI; ask the AI to list its assumptions about each table up front so wrong ones (like trusting the snapshot) surface earlier.]
