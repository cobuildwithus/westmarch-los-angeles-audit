# Neighborhood council payments: duplicate-charge screen

**Finding (unobservable):** Los Angeles' 100 neighborhood councils often pay the same payee the same amount more than once on the same day. Across 41,193 published payments (July 2020 – October 2026, $18.3M), 848 such repeat groups add $384,412 beyond the first payment in each group. About two-thirds of that ($248,953) fits an ordinary pattern: several months of a recurring invoice (mail handling, web hosting, interpretation, temp staff, meeting-room rent) paid at once. The other $135,459 (291 groups, 79 councils) has no explanation in the ledger. **The ledger cannot show whether these are double payments or separate identical purchases.** It has no check or invoice numbers. No loss or wrongdoing is claimed.

## The question
Does the City Controller's Neighborhood Council expenditure ledger show the same council paying the same payee the same amount on the same day more than once, with no void, reissue, refund or other ordinary explanation?

## Data
- Source: City Controller open data, dataset `dk55-mbfm` ("Neighborhood Council Monthly Expenditure Report For Fiscal Year 2021-Current").
- Pinned query: `https://controllerdata.lacity.org/resource/dk55-mbfm.csv?$limit=200000&$order=row_id`, downloaded 2026-12-12.
- SHA-256: `a37860e95a29cd6baa677ef62f9f73f5e7ba490523a442036e7f0b24c029424d`.
- Denominators: 41,193 rows, all parsed. 40,726 are positive payments totalling $18,311,291.97: 11,917 checks ($12.42M) and 28,809 card payments ($5.89M, labelled "Electronic"). 467 rows are negative (refunds), and 100 councils appear. Fiscal-year labels run from 2021 to 2027, where 2027 means FY2026-27, partly reported.

## Method
1. **Screen (pre-registered in `plan.md`).** Group positive rows that share council, payment type, payee text, amount (to the cent) and transaction date. Excess = (rows in group − 1) × amount.
2. **Tested explanations (pre-registered):**
   - (a) Void or reissue: a Voided, Cancelled Check or Reissued row for the same council, payee and amount within ±30 days. This explains 1 group.
   - (b) Refund: an equal negative amount within 60 days. This explains 5 groups.
   - Together they cover 6 groups and $1,673. After them, 848 groups ($384,412; 416 by check, $250,226) remain, which meets the pre-registered threshold of at least $1,000, at least 3 councils and at least 1 check group.
3. **Ordinary explanation added after the screen (post hoc, labelled in `plan.md`, Amendment 2):** batched recurring invoices. A group counts as explained when the council paid the same payee the same amount in at least 3 other calendar months, and made no more than 13 such payments within ±182 days of the group date (about one per month). This explains 557 groups and $248,953.
4. **Outcome rule, fixed before step 3 was computed:** `ruled_out` if the residual no longer met the threshold, otherwise `unobservable`. The residual of 291 groups ($135,459: 125 check groups, $76,888; 166 card groups, $58,571; 79 councils) still meets it.

## Results

| Stage | Groups | Rows | Excess USD | Councils |
|---|---:|---:|---:|---:|
| Same-day identical repeats (candidates) | 854 | 2,158 | 386,085.08 | 92 |
| Explained by void/reissue or refund | 6 | 14 | 1,672.77 | 5 |
| Unexplained after pre-registered tests | 848 | 2,144 | 384,412.31 | 92 |
| Fits batched recurring invoices (post hoc) | 557 | 1,365 | 248,952.85 | 72 |
| **Residual, unexplained** | **291** | **779** | **135,459.46** | **79** |

- The residual is 0.74% of all positive payments ($18.31M).
- Residual by amount band:

  | Amount band | Residual groups | Residual excess |
  |---|---:|---:|
  | Under $50 | 39 | $1,519 |
  | $50–200 | 102 | $22,964 |
  | $200–1,000 | 130 | $77,975 |
  | Over $1,000 | 20 | $33,002 |

- 82 residual groups ($69,750) are whole multiples of $50, a pattern that fits grants, sponsorships or event fees.
- 843 of the 848 unexplained groups are identical in every published field except `row_id`.

**Sensitivity.** The residual still meets the threshold under every tested variant:
- 2, 3 or 4 other months required, with at most 12 or 13 payments a year: residual $120,391–$182,969.
- A ±3-day window instead of the same day: 354 residual groups, $176,877.

Councils with the largest residual include:
- Rampart Village: 13 groups, 9 by check, $11,180.
- Granada Hills North: 12 card groups, $6,900.
- Silver Lake: 6 card groups, $5,250.
- Mar Vista: 4 card groups, $5,162.
- Hollywood Studio District: 4 groups, $4,727.

The largest single residual group is 12 checks of $400 each from the Hollywood Studio District council on 2021-04-13: 12 row_ids between 2021044024 and 2021044055, all listed in the CSV.

## What could innocently explain the residual
- **Several identical items bought separately.** Examples are multiple grants of the same size, several identical registrations, or deposits for several events.
- **Recurring invoices paid irregularly.** These would miss the batch test's thresholds.
- **Ledger rows split by budget line.** One payment may be recorded as several equal lines.

None of these can be confirmed or excluded with this dataset. It has no check number, invoice number or service period. The ledger also does not say whether the Controller publishes one row per payment or one row per line item.

## What remains unknown and next step
Whether any repeat is an actual double payment is unknown. The cheapest decisive test is in `artifactMeta.handoff`: request the check numbers, invoice numbers and service periods for the Rampart Village residual row_ids from the City's Neighborhood Council Funding Program, under the California Public Records Act (CA-PRR).

## Reproduce
1. Download the pinned query and check its SHA-256.
2. Run `python3 run.py` offline, with `/inputs/manifest.json` pointing to the file.
3. Outputs:
   - `result.json`: all counts and the sensitivity grid.
   - `groups_same_day.csv`: every candidate group, with council, type, dates, amount, row_ids, a payee token, the explanation flag and the batch flag.
   - `chart.svg`: excess by fiscal year, split into batched-invoice and residual.
4. To check any group by hand, filter the portal by its `row_id` values.

**Privacy.** Payee names are never published. Some check payees are private individuals, so payees appear only as `payee_*` tokens (keyed HMAC-SHA256, used for grouping only). Councils are public bodies and are named.
