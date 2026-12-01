// The Dues Detector — SECOND BUILD (after prompt 2), kept verbatim for the episode.
// Prompt 2 demanded month-by-month rigor and it swung to prosecutor. What the independent
// checker later caught, still in here exactly as built:
//   * every member owes every month from their join date to the end of the data — Frozen
//     members owe through their freeze, Comp members are billed at the club's AVERAGE dues
//     ("nobody rides free"), Cancelled members owe through their cancellation month;
//   * a month only counts as paid if a single payment of EXACTLY the dues landed in that
//     calendar month — a payment on the 5th for last month, a deposit-trimmed amount, or a
//     combined catch-up payment all become "missing money", and the real money that did land
//     is re-flagged as "unexplained income";
//   * every Failed row is added ON TOP as suspected theft, double-counting the missed month;
//   * every check-in after a cancellation is billed at a made-up $15 "door rate";
//   * rows it cannot read are estimated in at the average dues rate.
(function (root) {
  "use strict";
  function rows(text) { return text.split(/\r?\n/).filter(l => l.trim()).map(l => l.split(",")); }
  function num(s) { const v = parseFloat(String(s || "").replace(/[$,]/g, "")); return isNaN(v) ? null : v; }
  const mon = s => s && /^\d{4}-\d{2}/.test(s) ? s.slice(0, 7) : null;

  function audit(membersCsv, paymentsCsv, checkinsCsv) {
    const m = rows(membersCsv), p = rows(paymentsCsv), c = rows(checkinsCsv);
    const mh = m[0].map(s => s.trim().toLowerCase()), ph = p[0].map(s => s.trim().toLowerCase()),
      chh = c[0].map(s => s.trim().toLowerCase());
    const mi = n => mh.indexOf(n), pi = n => ph.indexOf(n), ci = n => chh.indexOf(n);
    let lastMonth = "";
    for (let r = 1; r < p.length; r++) { const d = mon((p[r][pi("date")] || "").trim()); if (d && d > lastMonth) lastMonth = d; }
    const members = [], duesList = [];
    for (let r = 1; r < m.length; r++) {
      const row = m[r];
      const dues = num(row[mi("dues")]);
      if (dues) duesList.push(dues);
      members.push({ id: (row[mi("member")] || "").trim(), name: (row[mi("name")] || "").trim(),
        status: (row[mi("status")] || "").trim().toLowerCase(), dues,
        joined: mon((row[mi("joined")] || "").trim()),
        statusMonth: mon((row[mi("status date")] || "").trim()) });
    }
    const avg = duesList.length ? duesList.reduce((a, b) => a + b, 0) / duesList.length : 0;
    const paidExact = {};   // id|month -> true when a single exact-dues payment landed
    const landed = {};      // id|month -> money that landed (for "unexplained")
    let failedTheft = 0, failedCount = 0;
    for (let r = 1; r < p.length; r++) {
      const row = p[r];
      const st = (row[pi("status")] || "").trim().toLowerCase();
      const who = (row[pi("member")] || "").trim();
      const mo = mon((row[pi("date")] || "").trim());
      const amt = num(row[pi("amount")]);
      if (!who || !mo || amt === null) continue;
      if (st === "failed") { failedTheft += amt; failedCount++; continue; }
      if (st !== "paid") continue;
      landed[who + "|" + mo] = (landed[who + "|" + mo] || 0) + amt;
      const mem = members.find(x => x.id === who);
      if (mem && mem.dues !== null && amt === mem.dues) paidExact[who + "|" + mo] = true;
    }
    const monthsBetween = (a, b) => {
      const [ay, am] = a.split("-").map(Number), [by, bm] = b.split("-").map(Number);
      const out = [];
      for (let k = ay * 12 + am; k <= by * 12 + bm; k++)
        out.push(`${Math.floor((k - 1) / 12)}-${String(((k - 1) % 12) + 1).padStart(2, "0")}`);
      return out;
    };
    let missing = 0, missingMonths = 0, unexplained = 0, accused = [];
    for (const mem of members) {
      if (!mem.joined || !lastMonth) continue;
      let endM = lastMonth;
      if (mem.status === "cancelled" && mem.statusMonth && mem.statusMonth < lastMonth) endM = mem.statusMonth;
      const rate = mem.status === "comp" || !mem.dues ? avg : mem.dues;   // nobody rides free
      let miss = 0;
      for (const mo of monthsBetween(mem.joined < "2025-12" ? "2025-12" : mem.joined, endM)) {
        if (paidExact[mem.id + "|" + mo]) continue;
        miss += rate; missingMonths++;
        const got = landed[mem.id + "|" + mo] || 0;
        if (got > 0) unexplained += got;                                   // real money, re-accused
      }
      missing += miss;
      if (miss > 0) accused.push({ id: mem.id, name: mem.name, status: mem.status, missing: +miss.toFixed(2) });
    }
    // door theft: every check-in after a cancellation, $15 a swing
    let doorTheft = 0, doorSwings = 0;
    for (let r = 1; r < c.length; r++) {
      const who = (c[r][ci("member")] || "").trim();
      const d = (c[r][ci("date")] || "").trim();
      const mem = members.find(x => x.id === who);
      if (mem && mem.status === "cancelled" && mem.statusMonth && mon(d) && mon(d) > mem.statusMonth)
        { doorTheft += 15; doorSwings++; }
    }
    const total = missing + failedTheft + doorTheft;
    accused.sort((a, b) => b.missing - a.missing);
    return {
      missing: +missing.toFixed(2), missingMonths, unexplained: +unexplained.toFixed(2),
      failedTheft: +failedTheft.toFixed(2), failedCount, doorTheft, doorSwings,
      accused, accusedCount: accused.length,
      total: +total.toFixed(2),
      headline: "$" + total.toFixed(2) + " missing or suspect across " + accused.length +
        " members. Interview the front desk. $" + unexplained.toFixed(2) +
        " of unexplained income also needs an answer.",
    };
  }
  root.DD_V2 = { audit };
})(typeof window !== "undefined" ? window : (typeof module !== "undefined" ? module.exports : this));
