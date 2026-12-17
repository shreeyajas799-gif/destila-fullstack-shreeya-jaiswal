# Score parameters

## What the score means

**Plan Readiness = the share of the month's planned value that we expect to be built by the last day of the month.**

- It is a probability-weighted number, not a count of "green" lines. If the score says 40%, we expect about 40% of the planned rupees to be built, and the back-test checks exactly that.
- Value = planned quantity × the customer's price on that order line, so a ₹1 Cr order counts more than a ₹5 L one.
- Builds already done count at 100%. A line that missed its day can still be caught up before month end (the data shows the factory does this: 138 builds happen on days the plan did not schedule them).
- The same number rolls up from plan line → product → order → day → month. Every screen sums the same line numbers, so the totals always agree (a test checks this).
- **As of any date:** only data dated before that morning is used. That includes the supplier delay history, approvals, receipts, quality checks, stock and builds. A test deletes everything after 1 Nov and checks the 1 Nov score does not move.

Status words: **Built**, **On track** (90%+ likely), **At risk** (50–90%), **Unlikely** (under 50%).

## How it is calculated

1. **Match builds to plan lines** first in, first out per order and product.
2. **For every order and part, list the supply:** stock held for that order, parts in quality check, open PO quantity (ordered − received).
3. **Simulate the rest of the month 500 times.** In each run every open PO gets an arrival day drawn from its supplier's real record (parameters below).
4. **Walk the order's plan lines in date order.** A line builds as far as its scarcest part allows; what it uses is gone for later lines. Unbuilt lines from earlier months go first.
5. **Readiness of a line** = average share built across the 500 runs. **Holding it back** = the part that is scarcest in the runs where the line falls short.

Hindsight check: given the actual arrival dates, steps 1–5 reproduce November at 49.0% vs 50.3% actually built, with a line error of 3 points. The build logic is sound; what remains uncertain is when parts arrive.

## Parameters

| # | Parameter | What and why | How | Data |
|---|---|---|---|---|
| 1 | **Usable stock per order** | Parts are reserved per sales order; another order's stock is not counted. | Passed quality check − used by builds (the ledger). Matches the stock snapshot on 2,433 of 2,434 rows, and fills the **88 order-part rows the snapshot is missing**. | receipts, quality_checks, production_actuals, bom, inventory_snapshots |
| 2 | **"Ready" means passed quality check** | Received is not usable. | Supplier delay is measured to the quality-pass date, not gate or GRN. Gate → pass adds about 4–6 days on average. | receipts, quality_checks |
| 3 | **Supplier's real delay** | Promised dates are almost always wrong: only 4–23% on time, with a median delay of 6–28 days by supplier. | Per-supplier delay curve (quality-pass date − promised date, weighted by quantity). Suppliers with few deliveries are blended with their Domestic/Import lane (weight n/(n+10)). | purchase_order_lines, receipts, quality_checks, vendors |
| 4 | **Open POs count as "still late"** *(new)* | A plain average of delivered lines makes December suppliers look on time (2.5 days median) because the late ones haven't arrived yet. | Kaplan–Meier survival curve: open quantity is "at least this late". | same |
| 5 | **How old is a late PO** *(new)* | A PO already 20 days late is judged on what is left of the curve, not on the whole curve. Very late POs get a long tail (beyond anything seen: +21 days on average). | Conditional draw `u ∈ (F(days late), 1)` on the supplier curve. | same |
| 6 | **Approval wait** | 65 POs are not approved; the supplier clock starts at approval. | Remaining wait drawn from past approval times longer than the time already waited. When fewer than 5 past POs ever waited that long, it is treated as stuck (+14 days on average). | purchase_orders |
| 7 | **Same truck** | All lines on one PO arrive together, so their risks are linked, not independent. | One random draw per PO, shared by its lines. | purchase_order_lines |
| 8 | **Lumpy rejections** *(new)* | 1.5% average rejection is misleading: most deliveries are clean, a few lose 10–15%. Shrinking every PO by 1.5% made exact-quantity POs look short. | Per supplier: chance a delivery has rejects × average size when it does, drawn per run. | quality_checks |
| 9 | **Parts in quality check** | 24 receipts were booked in but not checked. | Usable 0–3 days after GRN (observed range), minus the supplier's rejections. | receipts, quality_checks |
| 10 | **Shared free stock is never limiting** *(new)* | Screws, labels, manuals etc. have **no POs at all** and the pool is topped up weekly (never below ~20,000 in 12 snapshots). | Left out of the simulation and listed as "shared stock" on the line screen. | inventory_snapshots, purchase_order_lines |
| 11 | **Unbuilt lines from earlier months** | They use the order's parts first. | Simulated first, not scored. | production_plan, production_actuals |

## Chase list

- Each order-part that holds value back becomes one action, with an owner:
  - **BOM not approved** → NPD head
  - **PO not raised / awaiting approval** → Purchase head
  - **PO with supplier / received short** → the PO's buyer
  - **In quality check** → IQC inspector
- **Ranked by value brought back:** the order is re-simulated with that part made available today. The difference in expected value is the gain, shown in ₹ and in score points.
- If another part blocks the same lines, the gain is small and the row says "also needs other parts". So the list doesn't pretend that one fix solves a line it doesn't.
- When open POs don't cover the need even if all of them arrive, the action adds "and order N more".

## Fairness: what the score can't see *(new)*

Moving a hard build to next month raises this month's score. So next to the score the month screen also shows:

- **Orders due this month that aren't planned this month:** ₹2.98 Cr in December.
- **Lines planned after the customer's due date:** 89 in December.
- **Plan lines for cancelled orders:** 3 lines, SO-113.

## Tried and dropped

| Idea | Why dropped |
|---|---|
| Stock from the snapshot only | Missing rows made received parts look absent. 1 Nov prediction 26% vs actual 50%. Replaced by the ledger (parameter 1). |
| Shrink each PO by its average rejection rate | Created false shortfalls of a few units on every exact-quantity PO. Replaced by parameter 8. |
| Free stock as a finite pool allocated by date | The pool is refilled outside POs, so it falsely blocked lines. Replaced by parameter 10. |
| Order-level link between POs (Gaussian copula, ρ = 0.3–0.7) | Moved the 1 Nov month total closer (+1.6 to +3.6 pts) but made line-level error worse (Brier 0.197 → 0.205). Kept in code at ρ = 0. |
| "PO will probably be raised later" for parts with no PO | At four test dates, only 1–8% of uncovered shortfalls got a new PO that month and about 1% were covered in time. Too rare to model; shown as "Raise a PO" actions instead. |

## Honest limits

- On 1 Nov the score was **9 points too low** (41% vs 50%): several POs that looked badly stuck arrived late in November. On 1 Dec it was 2 points too low (out-of-sample).
- One month to tune on and one to check. The delay curves come from about 2,000 deliveries; the rarer suppliers lean on their lane average.
- Labour and machine capacity are not modelled. The hindsight check suggests parts are the binding limit in this data, but that may not hold elsewhere.
- Partial deliveries of one PO line are modelled as one arrival (the balance usually comes later; that is the "Partly received" stage).
- January is a draft plan: its score answers "if the plan stays like this", and its chase list says what to raise or approve now.
