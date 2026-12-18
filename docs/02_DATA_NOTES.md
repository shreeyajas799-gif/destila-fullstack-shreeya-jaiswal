# Data notes

Every rule runs in `backend/app/load.py` when the data is loaded and writes a row to the `data_issues` table. The app shows that table on the **Data issues** screen, and lines a rule touches carry a tag (for example *Stock record missing (estimated)*, *BOM not approved*). Nothing is changed silently.

## Problems that change the score

| # | Problem | Where / examples | What I did |
|---|---|---|---|
| 1 | **Stock snapshot is missing rows.** Parts received and passed quality but no snapshot row ever. | `inventory_snapshots`. 88 order-part rows (27,414 units) on 15 Dec; e.g. SO-128 / RM-MTB-75 (800 passed QC on 22 Oct, no row), SO-139 / RM-ICH-0001 | Stock = passed QC − used by builds. It equals the snapshot on 2,433 of 2,434 rows where both exist, so it is trustworthy. Lines using an estimated row are tagged. This was the biggest single fix: 1 Nov prediction 26% → 41% (actual 50%). |
| 2 | **Duplicate PO lines** (same `po_line_id`, identical row) | `purchase_order_lines`: PO-4184-1, PO-4206-1, PO-4250-1, PO-4258-1, PO-4266-1 | Kept one copy; otherwise the open quantity counts twice. |
| 3 | **Build rows that look duplicated but are not** | `production_actuals`: 73 rows in 29 identical groups (44 extra copies), e.g. 23 Nov SO-128 CH-75-AB: 30, 70, 110 three times | **Kept.** Built never exceeds the order quantity with them kept (0 orders over). They are catch-up builds of several plan lines on one day. Dropping them would hide 2,460 November units. |
| 4 | **Builds on days the plan did not schedule** | 138 rows, e.g. SO-140 CH-75-AS: 800 pcs on 30 Nov for lines planned 12–30 Nov | Builds are matched to the order's earliest unbuilt plan lines (first in, first out). |
| 5 | **Draft POs, no approval date** | `purchase_orders`: 65 rows, `approved_at` empty | Treated as "awaiting approval": wait for approval (given how long it has waited), then the supplier lead time. |
| 6 | **Received more than ordered** | 7 PO lines | Open quantity floored at 0. |
| 7 | **Received, no quality check** | `receipts`: 24 rows | "In quality check": usable 0–3 days later minus rejections. |
| 8 | **Plan lines for a cancelled order** | `production_plan`: 3 lines for SO-113 in December | Left out of the score; listed on the month screen to be removed. |
| 9 | **BOM lines pending approval** | `bom`: 32 lines (new products) | Used, tagged, and the part gets an "Approve the BOM" action for NPD. |
| 10 | **Shared free stock with no POs** | 10 parts (screws, labels, manuals, duct pipe…), 120 snapshot rows with empty `so_id` | Not missing data: a common pool refilled outside POs (never below ~20,000). Treated as never limiting, shown as "shared stock". |
| 11 | **Survivorship in supplier delays** | Median delay by promised month: Jul 23 d, Oct 13 d, Dec 2.5 d | Recent months look on time only because late POs haven't arrived. Kaplan–Meier survival treats open POs as "at least this late". |
| 12 | **Built more than ever received** | SO-127 / RM-PCB-BLDC (−140) | Stock floored at 0, flagged. |

## Problems flagged, no effect on the score

| # | Problem | Where | What I did |
|---|---|---|---|
| 13 | Gate date empty | `receipts`: 346 rows (64–69% of Jul–Aug, 3–5% after Oct) | Kept. Readiness uses the quality-check date, not the gate date. |
| 14 | GRN before gate | 6 receipts | Kept; GRN trusted. |
| 15 | Due date before order date | `sales_orders`: 2 orders | Flagged for sales. |
| 16 | Planned more than ordered | 2 order-products across all months | Flagged for planning. |

## Bonus inbox file

| # | Problem | What I did |
|---|---|---|
| 17 | `value_at_risk` is repeated on every part row of a product line (419 repeats). A column sum says ₹180 Cr; the real figure is ₹35 Cr. | Totals count each order + product + build day once. Screen says "each product line counted once". |
| 18 | `value_at_risk` empty on 12 rows | Filled with planned qty × that order line's price; tagged "value estimated". |

## Checks that found nothing

No orphan plan lines, no plan product without a BOM, no BOM part missing from `products`, no negative quantities, no quality check before GRN, `qty_received` always equals the sum of receipts, no duplicate receipt IDs.
