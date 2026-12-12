# Plan (written 2026-12-12, before outcomes were computed)

## Question
Does the City Controller's published Neighborhood Council expenditure ledger
(Socrata dataset `dk55-mbfm`, controllerdata.lacity.org) contain a pattern of
apparent duplicate payments: the same council paying the same payee the same
amount on the same day, more than once, with no void, reissue or refund in the
ledger that explains it?

## Population
All rows in one pinned snapshot of `dk55-mbfm` (fiscal-year labels 2021–2027,
100 councils). Rows are payments by the council's bank card ("Electronic") or
by City check ("Check").

## Definitions (fixed before looking at outcomes)
- Payee key: `transaction_details` upper-cased, whitespace collapsed. It is
  never published; it is reported only as a keyed hash token (`payee_*`).
- Exact-duplicate group: 2+ rows with identical council, payment type, payee
  key, amount (to the cent, amount > 0) and transaction date.
- Excess amount of a group: (rows − 1) × amount.
- Explanations tested, in order. A group is "explained" if any applies:
  1. Status: any row in the group, or another row with the same council, payee
     key and amount within ±30 days, has status Voided, Cancelled Check or
     Reissued (check was replaced).
  2. Reversal: a negative row of equal absolute amount for the same council and
     payee key within 60 days after the date (refund or chargeback).
  3. Ledger row duplication: the rows are identical in every published field
     except `row_id` (could be a publishing artefact; reported separately,
     not counted as unexplained payments).
- Comparison (sensitivity): the same screen with a ±3-day window in place of
  same-day, and per payment type.

## Pre-registered decision rule
- `supported` (pattern of unexplained apparent duplicates exists in the ledger)
  if unexplained exact-duplicate groups total ≥ $1,000 excess AND involve ≥ 3
  different councils AND at least one group is a Check payment.
- `ruled_out` otherwise.
- Even if `supported`, this shows only a ledger pattern. Legitimate repeat
  purchases (e.g. several identical registrations or items bought separately)
  cannot be told apart from double payments with this data; no loss or
  wrongdoing is claimed.

## Outputs
result.json (counts, denominators, totals by type and year), a group table
with council, date, amount, type, row_ids and payee token only, README.md.

## Amendment (2026-12-12, still before any outcome was computed)
Rule 3 cannot separate a publishing artefact from a real double charge: a card
merchant that bills twice produces two rows that also match in every field
except `row_id`. Rule 3 is therefore dropped as an *explanation*. Instead the
result reports, as a descriptive attribute, how many unexplained groups are
fully identical apart from `row_id`. Rules 1 and 2 and the decision rule are
unchanged.

## Amendment 2 (2026-12-12, written AFTER seeing the primary screen, BEFORE computing this test)
Primary screen outcome: the pre-registered rule fired (848 unexplained
same-day groups, $384,412 excess, 92 councils, 416 check groups). Private
inspection of payee types showed mostly recurring-service vendors (mail
handling, web hosting, interpretation, temp staffing, meeting-space rent).
Ordinary explanation added post hoc and labelled as such:

4. Batched recurring invoices: the same council paid the same payee the same
   amount in >= 3 other distinct calendar months (outside the group's month),
   AND the number of such payments in the window [D-182 days, D+182 days]
   is <= 13 (no more than about one per month around the batch).

Outcome mapping, fixed now:
- If the residual after explanations 1, 2 and 4 no longer meets the original
  decision rule (>= $1,000 excess, >= 3 councils, >= 1 check group), the
  duplicate-payment allegation is withdrawn: `ruled_out`.
- If the residual still meets it, the ledger cannot separate separate
  identical purchases from double payments (no invoice or check numbers):
  `unobservable`, with a handoff to obtain check/invoice records.
- `supported` is not available after this test, because the ledger has no
  field that could confirm a payment was a duplicate.
