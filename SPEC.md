# EP47 — The Dues Detector — SPEC (frozen before any implementation; tie-breaks live HERE)

A single-file offline web tool for gyms, studios and clubs. Load (1) the member roster,
(2) the billing/payments export, (3) the check-in log. Get every month of dues that went
missing between the roster and the drawer — named, dated, and priced — before anyone calls
it churn.

## Inputs

### members.csv — columns (header, case-insensitive, trimmed): Member, Name, Status, Joined, Dues, Billing Day, Status Date
- `Member`: non-empty id (e.g. M-014). Duplicate id → the FIRST row is kept, later rows refused
  ("duplicate member id — the first row was kept").
- `Name`: free text.
- `Status`: one of Active / Frozen / Cancelled / Comp (case-insensitive). Anything else → refused.
- `Joined`: valid YYYY-MM-DD date, else refused.
- `Dues`: money. Comp members may be 0.00; any other status needs ≥ 0.01 or the row is refused
  ("no usable dues"). Stored integer cents.
- `Billing Day`: integer 1–28, else refused ("billing day must be 1–28").
- `Status Date`: for Frozen and Cancelled, a REQUIRED valid date (the day the freeze/cancellation
  took effect); blank → refused ("frozen/cancelled with no status date"). For Active and Comp it
  may be blank; a non-blank invalid date → refused.

### payments.csv — columns: Payment, Date, Member, Amount, Status
- `Payment`: non-empty id. A later row reusing an id is HELD (listed, counted once — the first
  row stands).
- `Date`: valid YYYY-MM-DD, else refused.
- `Member`: non-empty, else refused. An id not on the (kept) roster → the row is PARKED
  ("payment for someone not on the roster") and touches no money.
- `Amount`: money > 0, else refused. Stored integer cents.
- `Status`: Paid / Failed / Refunded (case-insensitive), else refused.

### checkins.csv — columns: Date, Member
- `Date`: valid date, else refused.
- `Member`: non-empty, else refused; not on the kept roster → PARKED.

## Dates, months, arithmetic (both implementations, exactly)
- All money in INTEGER CENTS. halfUpDiv(a, b) = floor((2a + b) / (2b)) for a ≥ 0, b > 0.
- pct_tenths(part, base) = halfUpDiv(part * 1000, base) (parts here are never negative).
- A date is handled as (y, m, d) with a month index mi = y*12 + (m-1). Date comparisons use
  (y, m, d) tuples / serial day numbers; both implementations must validate real calendar dates
  (leap years included) and refuse impossible ones.
- **Audit window**: let E = the month index of the LATEST valid date on any kept payments.csv or
  checkins.csv row. The window is the 12 months [E-11 .. E]. (No "today" anywhere.)

## Billable member-months
For member m and window month M (billing date B = that month's `Billing Day`):
- Comp members are never billable.
- m is billable in M iff `Joined` ≤ B, and, when Status is Frozen or Cancelled, B < `Status Date`.
  (Active members have no upper bound.)
- expected(m, M) = m.dues (cents).

## Assigning money
Two passes, deterministic:
1. **Paid pass** — kept Paid rows, in order of (date, payment id): the payment's base month X is
   the calendar month of its date. With the LATE WINDOW dial W (0 / 7 / 14 days, default 7): if
   the payment's day-of-month ≤ W, the month X−1 is not earlier than the window start, the
   member was billable in X−1, and the member's running assigned total for X−1 is still 0, the
   payment is assigned to X−1 instead. Otherwise it is
   assigned to X. (Months outside the window still absorb assignments; they are simply not
   judged.)
2. **Refund pass** — kept Refunded rows, in order of (date, payment id): match to the LATEST
   earlier kept Paid row of the same member with the SAME amount, dated within 60 days before
   the refund, not already consumed by another refund. Matched → subtract the amount from the
   month that Paid row was assigned to. Unmatched → PARKED ("refund with no matching payment").
- Failed rows assign no money. A kept Failed row is evidence: it is counted for its member in
  its calendar month.

## Judging each billable member-month (forgive dial F = $0 / $5 / $15, default $5)
Let a = assigned cents, e = expected cents:
- a = 0 → **MISSED**, leak value = e.
- 0 < a < e − F → **SHORT**, leak value = e − a.
- e − F ≤ a < e (and a > 0) → **FORGIVEN** (listed in counts, forgiven value = e − a, no leak).
- a = e → OK.
- a > e → **OVERCHARGED**, over value = a − e (refund risk — its own bucket, never in the leak).
A month that is MISSED or SHORT and has ≥ 1 check-in by that member inside that calendar month
is additionally tagged **trained unpaid** (check-in count carried on the finding).

## Money outside the contract
Assigned money in a month where the member is NOT billable (frozen, cancelled, before joining,
or a Comp member) → **OFF-CONTRACT**, value = assigned for that month, reason = "comp membership"
if Comp, else "before joining" if Joined > B, else the member's status lowercased. Own bucket,
never in the leak. (Months before the window are not judged.)

## Check-in findings
- **Still training**: for Cancelled members, kept check-ins dated ≥ Status Date + ACCESS LAG dial
  A (0 / 7 / 30 days, default 7); for Frozen members, kept check-ins dated ≥ Status Date (no
  lag). Reported per member: count + last such check-in date. No dollars.
- **Comp list**: Comp members, listed unaccused, with their total check-ins inside the window.

## Failed-never-recovered
For each billable member-month judged MISSED or SHORT that has ≥ 1 kept Failed row for that
member in that calendar month: listed (member, month, failed count). Evidence only — the value
already lives in the leak.

## Totals, banner, self-audit
- expectedTotal = Σ expected over billable member-months (window only).
- assignedBillable = Σ assigned over billable member-months.
- leak = Σ MISSED + SHORT values. leakPct_tenths = pct_tenths(leak, expectedTotal).
- offContractValue, overValue, forgivenValue as above.
- **Verdict banner**: leakPct_tenths > 50 (5.0%) → **DO NOT CALL IT CHURN** (red). Else amber
  when leak > 0, green at 0.
- **Self-audit (all computed every run; any failure → DO NOT TRUST THIS AUDIT, red, findings
  withheld, reason printed):**
  1. roster tie: memberRows = keptMembers + refusedMembers; payments tie: paymentRows =
     keptPaid + keptFailed + keptRefunded + parkedPayments (orphans only) + heldPayments +
     refusedPayments;
     check-ins tie: checkinRows = keptCheckins + parkedCheckins + refusedCheckins.
  2. conservation: expectedTotal − leak − forgivenValue + overValue = assignedBillable (exact
     integer identity).
  3. refusal share ≤ 10.0% per file (pct_tenths of rows refused vs data rows, per file).
  4. order shuffle: the whole audit re-run with payments.csv and checkins.csv data rows in
     REVERSED order must produce identical expectedTotal, leak, assignedBillable, overValue,
     offContractValue (assignment passes sort by (date, id), so order cannot matter — proven,
     not assumed).
  The trust banner outranks the churn banner.

## Report fields (both implementations agree exactly)
- counts: memberRows, keptMembers, refusedMembers, paymentRows, keptPaid, keptFailed,
  keptRefunded, refundsMatched, parkedPayments, heldPayments, refusedPayments, checkinRows,
  keptCheckins, parkedCheckins, refusedCheckins, billableMonths, missedMonths, shortMonths,
  forgivenMonths, overMonths, offContractMonths, trainedUnpaidMonths, stillTrainingMembers,
  compMembers
- money: expectedTotal, assignedBillable, leak, missedValue, shortValue, forgivenValue,
  overValue, offContractValue
- leakPct_tenths
- findings[] (missed+short): {member, name, month "YYYY-MM", expected, assigned, value, kind
  (MISSED/SHORT), checkins} ordered value desc, then member asc, then month asc.
- leaders[]: per-member totals over findings: {member, name, value, months, checkins (Σ over
  those months)} ordered value desc, then member asc.
- over[]: {member, name, month, value} ordered value desc, member asc, month asc.
- offContract[]: {member, name, month, value, reason} ordered value desc, member asc, month asc.
- stillTraining[]: {member, name, status (lowercased), statusDate "YYYY-MM-DD", checkins,
  lastCheckin "YYYY-MM-DD"} ordered checkins desc, then member asc.
- failedEvidence[]: {member, name, month, fails} ordered month asc, then member asc.
- comps[]: {member, name, checkins} ordered checkins desc, then member asc.
- held[]: {file, line, id, reason}; parked[]: {file, line, id, reason}; refused[]: {file, line,
  id, reason} — each in file order (members, payments, checkins), line = 1-based data file line
  number (header = line 1).
- recon: {rosterTie, paymentsTie, checkinsTie, conservation, refusalSharesOk,
  refusedShareMembers_tenths, refusedSharePayments_tenths, refusedShareCheckins_tenths,
  shuffleOk, trusted, banner (the trust banner text or ""), verdict ("red"/"amber"/"green"),
  verdictBanner (churn banner text or "")}
- window: {from "YYYY-MM", to "YYYY-MM"}

## Settings (each must visibly move the output on the sample — C9)
1. forgiveC: 0 | 500 | 1500 (cents; default 500) — moves months between SHORT and FORGIVEN.
2. lateDays: 0 | 7 | 14 (default 7) — moves early-next-month payments between months.
3. accessLagDays: 0 | 7 | 30 (default 7) — moves cancelled members' check-ins in/out of
   "still training".

## The engine is exposed as window.DD.audit(membersCsv, paymentsCsv, checkinsCsv, settings) -> report.
