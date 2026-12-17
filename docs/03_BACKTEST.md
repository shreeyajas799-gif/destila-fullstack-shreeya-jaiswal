# Back-test

## Set-up

- **As of 1 Nov:** November final plan (208 lines, ₹17.62 Cr). Used only POs created, approvals given, receipts booked, quality checks done and builds made **before 1 Nov**. The supplier delay curves were fitted on that data alone. Truth = November builds matched to plan lines first in, first out, counted up to 30 Nov.
- **As of 1 Dec (out-of-sample):** December lines due 1–14 Dec (101 lines, ₹9.82 Cr), built by 14 Dec, because actuals stop there.
- **No leakage:** `tests/test_data.py::test_backtest_uses_only_past_data` deletes every receipt and build after 1 Nov and checks the 1 Nov score is identical.

## Result

| | We said | Got built | Gap | Line Brier | Order error |
|---|---|---|---|---|---|
| **1 Nov → November** | **41.1%** | **50.3%** | −9.2 pts | 0.197 | 24% |
| **1 Dec → 1–14 Dec** | **28.7%** | **30.8%** | −2.1 pts | 0.070 | 6% |

Calibration on 1 Nov (when we said X, how much got built):

| We said | Lines | Avg said | Built |
|---|---|---|---|
| 0–10% | 59 | 2% | 35% |
| 10–30% | 27 | 24% | 16% |
| 30–50% | 29 | 40% | 52% |
| 50–70% | 39 | 60% | 41% |
| 70–90% | 9 | 76% | 69% |
| 90–100% | 45 | 99% | 95% |

The 90–100% bucket is reliable. The 0–10% bucket is too pessimistic: about a third of those lines got built because "stuck" POs arrived late in November. One order (SO-140) also had a PO raised on 20 Nov that arrived in time.

## What changed because of the back-test

Each idea switched on one at a time (Brier = average squared error per line, lower is better):

| Version | 1 Nov said | 1 Nov Brier | 1 Dec said | 1 Dec Brier |
|---|---|---|---|---|
| v0 believe promised dates | 71.1% | 0.337 | 69.0% | 0.349 |
| v1 + supplier's real delay history | 67.9% | 0.292 | 56.1% | 0.227 |
| v2 + open POs count as still late (survival) | 62.2% | 0.249 | 52.0% | 0.182 |
| v3 + a late PO judged by its age | 43.2% | 0.229 | 32.2% | 0.083 |
| **v4 + approval wait, same-truck POs (final)** | **41.1%** | **0.197** | **28.7%** | **0.070** |

Believing promised dates overstates the month by **21 points** (November) and **38 points** (December).

### Fixes the back-test forced

1. **First run: 0%.** The free-stock pool (screws, labels) was treated as finite and allocated by date, so every line was "short of screws". Those parts have no POs at all and the pool is refilled weekly, so they are now never limiting.
2. **Then 26% vs 50%.** Lines with parts that were clearly received showed as blocked. Cause: the stock snapshot has no row for 55–88 order-part pairs. Switched to the ledger (passed QC − used), which matches the snapshot wherever both exist → 41%.
3. **Hindsight test.** I fed the simulation the real arrival dates: 49.0% vs 50.3%, line error 3 points. So the build logic is right and the remaining error is forecasting arrivals.
4. **Per-PO calibration.** On 484 open PO lines at 1 Nov, predicted arrival by 30 Nov averaged 64%; 64% actually arrived. Without age conditioning it was 75%; without survival, 80%.
5. **Exact-quantity POs looked short.** Shrinking each PO by the average rejection rate (1.5%) left every exact-quantity PO a few units short, capping lines below 100%. Rejections are now drawn per delivery.
6. **Tried and rejected:** linking an order's POs together (copula). It helped the month total but hurt line accuracy, so it stays off.

## What I would do next

- A second back-test month to tune the "very late PO" tail. That tail drives the 9-point miss on 1 Nov, and fixing it on one month would overfit.
- Calibrate the probabilities with isotonic regression once there are three or more months.
- Score "built on the planned day" as a second number. The data has it (`p_due` per line), but the brief's question is about the month.
