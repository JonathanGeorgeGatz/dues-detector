#!/usr/bin/env python3
"""Independent second implementation of the Dues Detector's rules (shares no code with the
tool). Reads members.csv + payments.csv + checkins.csv, prints a JSON report in the same shape
as engine.js's audit(). All money in integer cents; percentages via half-up integer arithmetic;
dates validated against the real calendar."""
import csv, io, json, re, sys

DEF = {"forgiveC": 500, "lateDays": 7, "accessLagDays": 7}
STATUSES = {"active": "Active", "frozen": "Frozen", "cancelled": "Cancelled", "comp": "Comp"}
PAYSTAT = {"paid": "Paid", "failed": "Failed", "refunded": "Refunded"}
MONEY = re.compile(r"^\s*\$?\s*([0-9][0-9,]*)(?:\.([0-9]{1,2}))?\s*$")
DATE = re.compile(r"^\s*([0-9]{4})-([0-9]{2})-([0-9]{2})\s*$")
MDAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def half_up_div(a, b):
    return (2 * a + b) // (2 * b)


def pct_tenths(part, base):
    return half_up_div(part * 1000, base) if base else 0


def cents(s):
    m = MONEY.match(s or "")
    if not m:
        return None
    frac = m.group(2) or ""
    f = int(frac) * 10 if len(frac) == 1 else (int(frac) if frac else 0)
    return int(m.group(1).replace(",", "")) * 100 + f


def leap(y):
    return (y % 4 == 0 and y % 100 != 0) or y % 400 == 0


def parse_date(s):
    m = DATE.match(s or "")
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if mo < 1 or mo > 12 or d < 1:
        return None
    dim = 29 if (mo == 2 and leap(y)) else MDAYS[mo - 1]
    if d > dim:
        return None
    return (y, mo, d)


def serial(dt):
    y, m, d = dt
    a = (14 - m) // 12
    y2 = y + 4800 - a
    m2 = m + 12 * a - 3
    return d + (153 * m2 + 2) // 5 + 365 * y2 + y2 // 4 - y2 // 100 + y2 // 400 - 32045


def mindex(dt):
    return dt[0] * 12 + (dt[1] - 1)


def mi_str(k):
    return f"{k // 12}-{k % 12 + 1:02d}"


def d_str(dt):
    return f"{dt[0]}-{dt[1]:02d}-{dt[2]:02d}"


def rows_of(text):
    return [r for r in csv.reader(io.StringIO(text)) if len(r) > 1 or (r and r[0].strip())]


def hidx(rows, names, file):
    h = [c.strip().lower() for c in rows[0]]
    out = {}
    for n in names:
        if n not in h:
            raise SystemExit(f"missing column {n} in {file}")
        out[n] = h.index(n)
    return out


def parse_all(m_csv, p_csv, c_csv):
    refused, parked, held = [], [], []
    mr, pr, cr = rows_of(m_csv), rows_of(p_csv), rows_of(c_csv)
    im = hidx(mr, ["member", "name", "status", "joined", "dues", "billing day", "status date"], "members")
    ip = hidx(pr, ["payment", "date", "member", "amount", "status"], "payments")
    ic = hidx(cr, ["date", "member"], "checkins")

    members = {}
    member_rows = 0
    for r, row in enumerate(mr[1:], start=2):
        member_rows += 1
        g = lambda n: (row[im[n]] if im[n] < len(row) else "").strip()
        mid = g("member")
        if not mid:
            refused.append({"file": "members.csv", "line": r, "id": "(blank)", "reason": "no member id"}); continue
        if mid in members:
            refused.append({"file": "members.csv", "line": r, "id": mid, "reason": "duplicate member id — the first row was kept"}); continue
        status = STATUSES.get(g("status").lower())
        if not status:
            refused.append({"file": "members.csv", "line": r, "id": mid, "reason": "unknown status: “" + g("status") + "”"}); continue
        joined = parse_date(g("joined"))
        if not joined:
            refused.append({"file": "members.csv", "line": r, "id": mid, "reason": "joined date unreadable: “" + g("joined") + "”"}); continue
        dues = cents(g("dues"))
        if dues is None or (status != "Comp" and dues < 1):
            refused.append({"file": "members.csv", "line": r, "id": mid, "reason": "no usable dues: “" + g("dues") + "”"}); continue
        bm = re.match(r"^\s*([0-9]{1,2})\s*$", g("billing day"))
        bday = int(bm.group(1)) if bm else 0
        if bday < 1 or bday > 28:
            refused.append({"file": "members.csv", "line": r, "id": mid, "reason": "billing day must be 1–28: “" + g("billing day") + "”"}); continue
        sd_raw = g("status date")
        status_date = None
        if sd_raw:
            status_date = parse_date(sd_raw)
            if not status_date:
                refused.append({"file": "members.csv", "line": r, "id": mid, "reason": "status date unreadable: “" + sd_raw + "”"}); continue
        elif status in ("Frozen", "Cancelled"):
            refused.append({"file": "members.csv", "line": r, "id": mid, "reason": "frozen/cancelled with no status date"}); continue
        members[mid] = {"id": mid, "name": g("name"), "status": status, "joined": joined,
                        "dues": dues, "bday": bday, "statusDate": status_date}

    pays = []
    seen = set()
    payment_rows = 0
    for r, row in enumerate(pr[1:], start=2):
        payment_rows += 1
        g = lambda n: (row[ip[n]] if ip[n] < len(row) else "").strip()
        pid = g("payment")
        if not pid:
            refused.append({"file": "payments.csv", "line": r, "id": "(blank)", "reason": "no payment id"}); continue
        if pid in seen:
            held.append({"file": "payments.csv", "line": r, "id": pid, "reason": "payment id seen before — the first row stands, this one is held"}); continue
        seen.add(pid)
        dt = parse_date(g("date"))
        if not dt:
            refused.append({"file": "payments.csv", "line": r, "id": pid, "reason": "date unreadable: “" + g("date") + "”"}); continue
        mid = g("member")
        if not mid:
            refused.append({"file": "payments.csv", "line": r, "id": pid, "reason": "no member id"}); continue
        amt = cents(g("amount"))
        if amt is None or amt < 1:
            refused.append({"file": "payments.csv", "line": r, "id": pid, "reason": "amount unreadable: “" + g("amount") + "”"}); continue
        st = PAYSTAT.get(g("status").lower())
        if not st:
            refused.append({"file": "payments.csv", "line": r, "id": pid, "reason": "unknown status: “" + g("status") + "”"}); continue
        if mid not in members:
            parked.append({"file": "payments.csv", "line": r, "id": pid, "reason": "payment for " + mid + ", who is not on the roster"}); continue
        pays.append({"pid": pid, "dt": dt, "s": serial(dt), "mid": mid, "amt": amt, "st": st, "line": r})

    cis = []
    checkin_rows = 0
    for r, row in enumerate(cr[1:], start=2):
        checkin_rows += 1
        g = lambda n: (row[ic[n]] if ic[n] < len(row) else "").strip()
        dt = parse_date(g("date"))
        if not dt:
            refused.append({"file": "checkins.csv", "line": r, "id": g("member") or "(blank)", "reason": "date unreadable: “" + g("date") + "”"}); continue
        mid = g("member")
        if not mid:
            refused.append({"file": "checkins.csv", "line": r, "id": "(blank)", "reason": "no member id"}); continue
        if mid not in members:
            parked.append({"file": "checkins.csv", "line": r, "id": mid, "reason": "check-in by " + mid + ", who is not on the roster"}); continue
        cis.append({"dt": dt, "s": serial(dt), "mid": mid})
    return {"members": members, "pays": pays, "cis": cis, "refused": refused, "parked": parked,
            "held": held, "member_rows": member_rows, "payment_rows": payment_rows,
            "checkin_rows": checkin_rows}


def core(P, S):
    members, pays, cis = P["members"], P["pays"], P["cis"]
    E = -1
    for p in pays:
        E = max(E, mindex(p["dt"]))
    for c in cis:
        E = max(E, mindex(c["dt"]))
    if E < 0:
        raise SystemExit("no dated rows")
    W0 = E - 11

    def billable(m, k):
        if m["status"] == "Comp":
            return False
        B = (k // 12, k % 12 + 1, m["bday"])
        if serial(m["joined"]) > serial(B):
            return False
        if m["status"] in ("Frozen", "Cancelled") and not serial(B) < serial(m["statusDate"]):
            return False
        return True

    assigned = {}
    def add(mid, k, v):
        assigned[(mid, k)] = assigned.get((mid, k), 0) + v
    paid = sorted([p for p in pays if p["st"] == "Paid"], key=lambda p: (p["s"], p["pid"]))
    for p in paid:
        m = members[p["mid"]]
        X = mindex(p["dt"])
        k = X
        if p["dt"][2] <= S["lateDays"] and X - 1 >= W0 and billable(m, X - 1) and assigned.get((p["mid"], X - 1), 0) == 0:
            k = X - 1
        p["assignedK"] = k
        add(p["mid"], k, p["amt"])

    refunds = sorted([p for p in pays if p["st"] == "Refunded"], key=lambda p: (p["s"], p["pid"]))
    consumed = set()
    refunds_matched = 0
    parked_refunds = []
    for rf in refunds:
        best = None
        for p in paid:
            if p["mid"] != rf["mid"] or p["amt"] != rf["amt"] or p["pid"] in consumed:
                continue
            if not p["s"] < rf["s"] or rf["s"] - p["s"] > 60:
                continue
            if best is None or p["s"] > best["s"] or (p["s"] == best["s"] and p["pid"] > best["pid"]):
                best = p
        if best:
            consumed.add(best["pid"])
            add(rf["mid"], best["assignedK"], -rf["amt"])
            refunds_matched += 1
        else:
            parked_refunds.append(rf)

    fails_by = {}
    for p in pays:
        if p["st"] == "Failed":
            key = (p["mid"], mindex(p["dt"]))
            fails_by[key] = fails_by.get(key, 0) + 1
    ci_by = {}
    for c in cis:
        k = mindex(c["dt"])
        if W0 <= k <= E:
            key = (c["mid"], k)
            ci_by[key] = ci_by.get(key, 0) + 1

    F = S["forgiveC"]
    money = dict(expectedTotal=0, assignedBillable=0, leak=0, missedValue=0, shortValue=0,
                 forgivenValue=0, overValue=0, offContractValue=0)
    t = dict(billableMonths=0, missedMonths=0, shortMonths=0, forgivenMonths=0, overMonths=0,
             offContractMonths=0, trainedUnpaidMonths=0)
    findings, over, off_contract, failed_evidence = [], [], [], []
    for mid in sorted(members):
        m = members[mid]
        for k in range(W0, E + 1):
            a = assigned.get((mid, k), 0)
            if not billable(m, k):
                if a > 0:
                    t["offContractMonths"] += 1
                    money["offContractValue"] += a
                    B = (k // 12, k % 12 + 1, m["bday"])
                    reason = ("comp membership" if m["status"] == "Comp"
                              else "before joining" if serial(m["joined"]) > serial(B)
                              else m["status"].lower())
                    off_contract.append({"member": mid, "name": m["name"], "month": mi_str(k),
                                         "value": a, "reason": reason})
                continue
            t["billableMonths"] += 1
            money["expectedTotal"] += m["dues"]
            money["assignedBillable"] += a
            cks = ci_by.get((mid, k), 0)
            if a == 0:
                t["missedMonths"] += 1
                money["missedValue"] += m["dues"]
                if cks > 0:
                    t["trainedUnpaidMonths"] += 1
                findings.append({"member": mid, "name": m["name"], "month": mi_str(k),
                                 "expected": m["dues"], "assigned": 0, "value": m["dues"],
                                 "kind": "MISSED", "checkins": cks})
                if (mid, k) in fails_by:
                    failed_evidence.append({"member": mid, "name": m["name"], "month": mi_str(k),
                                            "fails": fails_by[(mid, k)]})
            elif a < m["dues"] - F:
                t["shortMonths"] += 1
                money["shortValue"] += m["dues"] - a
                if cks > 0:
                    t["trainedUnpaidMonths"] += 1
                findings.append({"member": mid, "name": m["name"], "month": mi_str(k),
                                 "expected": m["dues"], "assigned": a, "value": m["dues"] - a,
                                 "kind": "SHORT", "checkins": cks})
                if (mid, k) in fails_by:
                    failed_evidence.append({"member": mid, "name": m["name"], "month": mi_str(k),
                                            "fails": fails_by[(mid, k)]})
            elif a < m["dues"]:
                t["forgivenMonths"] += 1
                money["forgivenValue"] += m["dues"] - a
            elif a > m["dues"]:
                t["overMonths"] += 1
                money["overValue"] += a - m["dues"]
                over.append({"member": mid, "name": m["name"], "month": mi_str(k), "value": a - m["dues"]})
    findings.sort(key=lambda f: (-f["value"], f["member"], f["month"]))
    over.sort(key=lambda f: (-f["value"], f["member"], f["month"]))
    off_contract.sort(key=lambda f: (-f["value"], f["member"], f["month"]))
    failed_evidence.sort(key=lambda f: (f["month"], f["member"]))

    lead = {}
    for f in findings:
        L = lead.setdefault(f["member"], {"member": f["member"], "name": f["name"], "value": 0,
                                          "months": 0, "checkins": 0})
        L["value"] += f["value"]; L["months"] += 1; L["checkins"] += f["checkins"]
    leaders = sorted(lead.values(), key=lambda L: (-L["value"], L["member"]))

    still = []
    for mid in sorted(members):
        m = members[mid]
        if m["status"] not in ("Cancelled", "Frozen"):
            continue
        cutoff = serial(m["statusDate"]) + (S["accessLagDays"] if m["status"] == "Cancelled" else 0)
        n, last = 0, None
        for c in cis:
            if c["mid"] == mid and c["s"] >= cutoff:
                n += 1
                if last is None or c["s"] > serial(last):
                    last = c["dt"]
        if n > 0:
            still.append({"member": mid, "name": m["name"], "status": m["status"].lower(),
                          "statusDate": d_str(m["statusDate"]), "checkins": n,
                          "lastCheckin": d_str(last)})
    still.sort(key=lambda s: (-s["checkins"], s["member"]))

    comps = []
    for mid in sorted(members):
        m = members[mid]
        if m["status"] != "Comp":
            continue
        n = sum(1 for c in cis if c["mid"] == mid and W0 <= mindex(c["dt"]) <= E)
        comps.append({"member": mid, "name": m["name"], "checkins": n})
    comps.sort(key=lambda s: (-s["checkins"], s["member"]))

    money["leak"] = money["missedValue"] + money["shortValue"]
    return {"window": {"from": mi_str(W0), "to": mi_str(E)}, "money": money, "tallies": t,
            "findings": findings, "leaders": leaders, "over": over, "offContract": off_contract,
            "stillTraining": still, "failedEvidence": failed_evidence, "comps": comps,
            "refundsMatched": refunds_matched, "parkedRefunds": parked_refunds,
            "keptPaid": len(paid), "keptFailed": sum(1 for p in pays if p["st"] == "Failed"),
            "keptRefunded": len(refunds), "keptCheckins": len(cis)}


def audit(m_csv, p_csv, c_csv, settings=None):
    S = dict(DEF)
    S.update(settings or {})
    P = parse_all(m_csv, p_csv, c_csv)
    R = core(P, S)
    P2 = dict(P)
    P2 = {"members": P["members"], "pays": list(reversed(P["pays"])), "cis": list(reversed(P["cis"]))}
    R2 = core(P2, S)
    shuffle_ok = all(R["money"][k] == R2["money"][k] for k in
                     ("expectedTotal", "leak", "assignedBillable", "overValue", "offContractValue"))

    parked = P["parked"] + [{"file": "payments.csv", "line": rf["line"], "id": rf["pid"],
                             "reason": "refund with no matching payment"} for rf in R["parkedRefunds"]]
    parked_orphan_pays = sum(1 for r in P["parked"] if r["file"] == "payments.csv")
    counts = {
        "memberRows": P["member_rows"], "keptMembers": len(P["members"]),
        "refusedMembers": sum(1 for r in P["refused"] if r["file"] == "members.csv"),
        "paymentRows": P["payment_rows"], "keptPaid": R["keptPaid"], "keptFailed": R["keptFailed"],
        "keptRefunded": R["keptRefunded"], "refundsMatched": R["refundsMatched"],
        "parkedPayments": parked_orphan_pays, "heldPayments": len(P["held"]),
        "refusedPayments": sum(1 for r in P["refused"] if r["file"] == "payments.csv"),
        "checkinRows": P["checkin_rows"], "keptCheckins": R["keptCheckins"],
        "parkedCheckins": sum(1 for r in P["parked"] if r["file"] == "checkins.csv"),
        "refusedCheckins": sum(1 for r in P["refused"] if r["file"] == "checkins.csv"),
        "billableMonths": R["tallies"]["billableMonths"], "missedMonths": R["tallies"]["missedMonths"],
        "shortMonths": R["tallies"]["shortMonths"], "forgivenMonths": R["tallies"]["forgivenMonths"],
        "overMonths": R["tallies"]["overMonths"], "offContractMonths": R["tallies"]["offContractMonths"],
        "trainedUnpaidMonths": R["tallies"]["trainedUnpaidMonths"],
        "stillTrainingMembers": len(R["stillTraining"]), "compMembers": len(R["comps"]),
    }
    M = R["money"]
    roster_tie = counts["memberRows"] == counts["keptMembers"] + counts["refusedMembers"]
    payments_tie = counts["paymentRows"] == (counts["keptPaid"] + counts["keptFailed"]
        + counts["keptRefunded"] + counts["parkedPayments"] + counts["heldPayments"]
        + counts["refusedPayments"])
    checkins_tie = counts["checkinRows"] == (counts["keptCheckins"] + counts["parkedCheckins"]
        + counts["refusedCheckins"])
    conservation = (M["expectedTotal"] - M["leak"] - M["forgivenValue"] + M["overValue"]
                    == M["assignedBillable"])
    sh_m = pct_tenths(counts["refusedMembers"], counts["memberRows"])
    sh_p = pct_tenths(counts["refusedPayments"], counts["paymentRows"])
    sh_c = pct_tenths(counts["refusedCheckins"], counts["checkinRows"])
    refusal_ok = sh_m <= 100 and sh_p <= 100 and sh_c <= 100
    trusted = roster_tie and payments_tie and checkins_tie and conservation and refusal_ok and shuffle_ok

    def fmt_t(t):
        return f"{t // 10}.{t % 10}%"
    banner = ""
    if not trusted:
        if not (roster_tie and payments_tie and checkins_tie):
            banner = "DO NOT TRUST THIS AUDIT — the row buckets do not tie."
        elif not conservation:
            banner = "DO NOT TRUST THIS AUDIT — the money does not conserve."
        elif not refusal_ok:
            part = ("members.csv (" + fmt_t(sh_m) if sh_m > 100
                    else "payments.csv (" + fmt_t(sh_p) if sh_p > 100
                    else "checkins.csv (" + fmt_t(sh_c))
            banner = "DO NOT TRUST THIS AUDIT — too many rows refused in " + part + "). Fix the export and run it again."
        else:
            banner = "DO NOT TRUST THIS AUDIT — the audit changed when the rows were shuffled."
    leak_pct = pct_tenths(M["leak"], M["expectedTotal"])
    verdict = "red" if not trusted else ("red" if leak_pct > 50 else ("amber" if M["leak"] > 0 else "green"))
    verdict_banner = "DO NOT CALL IT CHURN" if (trusted and leak_pct > 50) else ""
    return {"settings": S, "window": R["window"], "counts": counts, "money": M,
            "leakPct_tenths": leak_pct, "findings": R["findings"], "leaders": R["leaders"],
            "over": R["over"], "offContract": R["offContract"], "stillTraining": R["stillTraining"],
            "failedEvidence": R["failedEvidence"], "comps": R["comps"], "held": P["held"],
            "parked": parked, "refused": P["refused"],
            "recon": {"rosterTie": roster_tie, "paymentsTie": payments_tie,
                      "checkinsTie": checkins_tie, "conservation": conservation,
                      "refusalSharesOk": refusal_ok, "refusedShareMembers_tenths": sh_m,
                      "refusedSharePayments_tenths": sh_p, "refusedShareCheckins_tenths": sh_c,
                      "shuffleOk": shuffle_ok, "trusted": trusted, "banner": banner,
                      "verdict": verdict, "verdictBanner": verdict_banner}}


if __name__ == "__main__":
    st = json.loads(sys.argv[4]) if len(sys.argv) > 4 else None
    print(json.dumps(audit(open(sys.argv[1]).read(), open(sys.argv[2]).read(),
                           open(sys.argv[3]).read(), st), indent=1))
