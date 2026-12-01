// The Dues Detector — FIRST BUILD (prompt 1), kept verbatim for the episode.
// Its sins, exactly as the naive build made them:
//   * membership is binary: a member is "current" if ANY Paid payment exists in the last 90
//     days of the data — never month by month, so a card that died in July looks like one
//     month behind, and a member who paid September but missed October and November looks fine;
//   * a behind member is valued at ONE month of dues, whatever is actually missing;
//   * Failed rows are skipped ("the processor retries these automatically");
//   * amounts are never compared to dues — a short month or a double charge is invisible;
//   * Frozen / Cancelled / Comp members are simply dropped, status dates never read, so money
//     charged after a freeze and badges that still open the door do not exist here;
//   * naive split(",") parsing, floats everywhere, unreadable rows silently skipped.
(function (root) {
  "use strict";
  function rows(text) { return text.split(/\r?\n/).filter(l => l.trim()).map(l => l.split(",")); }
  function num(s) { const v = parseFloat(String(s || "").replace(/[$,]/g, "")); return isNaN(v) ? null : v; }

  function audit(membersCsv, paymentsCsv, checkinsCsv) {
    const m = rows(membersCsv), p = rows(paymentsCsv);
    const mh = m[0].map(s => s.trim().toLowerCase()), ph = p[0].map(s => s.trim().toLowerCase());
    const mi = n => mh.indexOf(n), pi = n => ph.indexOf(n);
    const members = [];
    for (let r = 1; r < m.length; r++) {
      const row = m[r];
      if ((row[mi("status")] || "").trim().toLowerCase() !== "active") continue; // everyone else dropped
      const dues = num(row[mi("dues")]);
      if (dues === null) continue;                                               // silently skipped
      members.push({ id: (row[mi("member")] || "").trim(), name: (row[mi("name")] || "").trim(), dues });
    }
    let lastDate = "";
    const lastPaid = {};
    for (let r = 1; r < p.length; r++) {
      const row = p[r];
      const st = (row[pi("status")] || "").trim().toLowerCase();
      if (st !== "paid") continue;                                               // Failed = "retries itself"
      const d = (row[pi("date")] || "").trim();
      const who = (row[pi("member")] || "").trim();
      if (!d || !who) continue;
      if (d > lastDate) lastDate = d;
      if (!lastPaid[who] || d > lastPaid[who]) lastPaid[who] = d;
    }
    // "current" = paid inside the last 90 days of the data
    const end = new Date(lastDate);
    const cutoff = new Date(end.getTime() - 90 * 86400000).toISOString().slice(0, 10);
    const behind = [];
    let toCollect = 0;
    for (const mm of members) {
      const lp = lastPaid[mm.id] || "";
      if (lp >= cutoff) continue;
      behind.push({ id: mm.id, name: mm.name, lastPaid: lp || "never", owes: mm.dues });
      toCollect += mm.dues;                                                      // ONE month each
    }
    const rate = members.length ? (members.length - behind.length) / members.length * 100 : 100;
    return {
      activeMembers: members.length, behind,
      toCollect: +toCollect.toFixed(2),
      collectionRate: +rate.toFixed(1),
      headline: behind.length + " members behind, $" + toCollect.toFixed(2) +
        " to collect — collection rate " + rate.toFixed(1) + "%. Billing looks healthy.",
    };
  }
  root.DD_V1 = { audit };
})(typeof window !== "undefined" ? window : (typeof module !== "undefined" ? module.exports : this));
