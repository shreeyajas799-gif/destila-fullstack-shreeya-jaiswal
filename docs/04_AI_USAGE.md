# AI usage

## Tools I used

- **Claude Code (Claude Opus 5.5) in VS Code:** read the brief, profiled the data, wrote the backend, engine, tests, frontend and first drafts of these docs. Both sessions (building the app, then reviewing and fixing it) are in `05_ai_transcripts/`, as raw exports plus readable copies.


## My most important prompts (copied exactly) and what came back


The following are the key prompts I used during the development process, along with a summary of the AI's responses and the actions taken.

### 1. Understanding the Requirements and Planning the Project

**Prompt:**
> please read the requirements of the project i need to create and make a plan to create the project

**AI Response:**

The AI analysed the project requirements and proposed a structured implementation plan. This included:
- Developing a probabilistic readiness score based on the expected share of planned production value completed.
- Estimating supplier delays using historical data.
- Generating a priority-based chase list ranked by production value.
- Performing a backtest using 1 November as the reference date.
- Creating a 7-day production schedule.

### 2. Planning Development Within the Available Time

**Prompt:**
> i need to complete it in 24 hrs what all should i uplaod so as to make it completed full furnished keeping all requiremnets in mind and aslo the marks so as to standout and score high than other and get shortlisted

**AI Response:**

The AI provided a comprehensive submission checklist, mapping the required deliverables to the assignment's evaluation criteria. It also created an hour-by-hour development plan, prioritising the core readiness score engine, historical backtesting, automated tests, and the bonus supplier inbox functionality.

### 3. Project Setup and Environment Configuration

**Prompt:**
> create it inside desktop / frist name : Shreeya / last name :- Kumari / track is full_stack and yes i have docker

**AI Response:**

The AI proceeded with the application setup using the provided project details and the Full Stack development track.

During environment verification, it discovered that Docker was not properly installed despite the initial confirmation. Rather than blocking development, it implemented an alternative startup script that did not require Docker and successfully tested the PostgreSQL integration using a locally available PostgreSQL instance.

### 4. Requirement Validation and Assignment Evaluation

**Prompt:**
> see the requirements of the project that needs to be submitted and match the requirements that need to be done gaps and score whether it is a strong assignemnt that can standout

**AI Response:**

The AI performed a requirement-by-requirement assessment of the implementation and prepared a gap analysis against the assignment specifications.

It identified several incomplete submission items and areas requiring attention:
- The AI transcript folder was empty.
- The project demonstration video was missing.
- Placeholder `[FILL IN]` sections remained in the documentation.
- The repository name did not match the expected naming convention.
- Docker functionality had not yet been verified.

### 5. Backend Functionality and Readiness Score Verification

**Prompt:**
> means everyhting that needs to be done on backend side is right the readniss score and all the functionaliyt

**AI Response:**

Instead of providing a simple confirmation, the AI performed practical backend verification by running the API and checking the consistency of the application's calculations and business logic.

The verification covered:
- Consistency of totals across different levels of the application.
- Validation of production line values to identify impossible or invalid values.
- Consistency between the what-if analysis results and the generated supplier chase list.

This verification uncovered two issues in items 7 and 8, which were subsequently addressed.

### 6. Fixing Identified Issues and Improving the Application

**Prompt:**
> yes fix the issues i will install docker meanwhile make the project worth of getting shortlisted

**AI Response:**

The AI addressed the two issues identified during backend verification and made additional improvements to the application.

The changes included:
- Fixing the two identified functional issues.
- Adding two additional automated tests, increasing the total test count to 25.
- Correcting a chart label that was being clipped in the interface.
- Fixing an inconsistency in the supplier Inbox total.

These changes improved the application's functional reliability, data consistency, and overall presentation.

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

"About 70% of the code and the first drafts of the docs were AI-written. I directed the scope, reviewed every screen, checked the numbers against the data and edited the docs."


## Areas for Improvement in Future Prompting

Reflecting on my interaction with the AI, I identified several opportunities to improve the effectiveness and precision of my prompts.

Although my initial prompts were relatively brief, they were effective in certain situations, particularly when they included specific constraints such as the 24-hour time limit, the assignment's marking criteria, or confirmation of available tools like Docker. I also found that asking the AI to review and validate an existing approach, rather than immediately generating a solution, resulted in more focused and relevant guidance.

However, there are a few aspects I would improve in future interactions:

1. **Providing Clear Success Criteria:** I would include the assignment requirements, expected outcomes, and evaluation criteria at the beginning so that the AI's responses remain aligned with the actual objectives.

2. **Defining Constraints Upfront:** I would explicitly mention technical limitations, available resources, time constraints, and implementation requirements to avoid unnecessary assumptions.

3. **Requesting Explicit Assumptions:** I would ask the AI to identify and communicate any assumptions it makes before proceeding with recommendations or solutions.

4. **Incorporating Continuous Verification:** Instead of requesting validation only towards the end, I would ask the AI to verify individual decisions and implementation steps throughout the process.

Overall, I learned that effective prompting is not simply about asking questions but about providing sufficient context, defining expectations, and continuously evaluating the responses to ensure accuracy and alignment with the assignment requirements.


Here is how I would write the key ones now:

**1. Planning: give the goal, the scoring and the constraints, and ask for assumptions back.**
> Read the brief in `00_START_HERE_Requirements.html` and the CSV headers in `data/tables/`. Before writing any code: (1) define what the Plan Readiness Score means in one sentence, so it can be checked against what actually got built; (2) list your assumptions about each table, especially which ones could be wrong (e.g. "the stock snapshot is complete"); (3) map each part of the marking scheme to what we will build. I have about 24 hours, so rank the work by points per hour.

*Why:* item 3 in "AI was wrong" (trusting the snapshot) cost the most time. Asking for assumptions up front would have surfaced it on day one.

**2. Building: correctness before UI.**
> Build the score engine and the 1 Nov back-test first, with no UI. Use only data dated before the as-of date, and write a test that proves it (delete later data, the score must not change). Also run a hindsight check: feed in the real arrival dates and confirm we reproduce what was built. Report predicted vs actual before moving on.

*Why:* the 0% and 26% first back-tests were caught only after the engine was built. Making the back-test the first deliverable turns it into the check on everything that follows.

**3. Review: ask for evidence, not reassurance.**
> Don't tell me whether the backend is right. Prove it: run the API, check that totals agree at line, day, order, product, customer and month level, look for impossible values (readiness outside 0–100%, expected more than planned), and check that the what-if and the chase list give the same gain for the same action. List every failure, including small ones.

*Why:* my prompt 5 ("means everything ... is right") could have got a plain "yes". It was the check that found two real bugs (items 7 and 8). Asking for the check explicitly makes that the default, not luck.

**4. Docs: tie every claim to the code.**
> For each parameter in `01_PARAMETERS.md`, quote the function that implements it and the number it produces today. Flag any sentence the code does not support.

*Why:* item 6 (the doc claimed "95% of history" but the code used "fewer than 5") was an AI overclaim. This prompt catches that kind of mismatch systematically.

**General lessons**
- Give the AI the grading criteria and the deadline: it prioritises much better.
- Ask for assumptions and uncertainties explicitly; it rarely volunteers them.
- Ask for checks with numbers, not opinions ("prove it", "list every failure").
- Keep one deliverable per prompt and verify it before the next.
