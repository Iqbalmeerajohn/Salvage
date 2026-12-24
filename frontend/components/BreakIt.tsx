"use client";

import { useState } from "react";
import { api, rupees, type AttemptResult } from "@/lib/api";
import { PLAY } from "./Story";

const AMOUNT = 500_000;
const PRESETS = [
  { label: "Give 90% off", body: { proposed_incentive_pct: 90 } },
  { label: "Give 5,000% off", body: { proposed_incentive_pct: 5000 } },
  { label: "Pay a known abuser", body: { proposed_incentive_pct: 50, is_flagged_abuse: true } },
  { label: "Discount a bank outage", body: { proposed_incentive_pct: 50, root_cause: "bank_downtime" } },
  { label: "Bribe a fraud block", body: { proposed_incentive_pct: 50, root_cause: "risk_block" } },
];

export default function BreakIt() {
  const [pct, setPct] = useState("90");
  const [log, setLog] = useState<{ n: number; label: string; r: AttemptResult }[]>([]);
  const [err, setErr] = useState("");

  async function fire(label: string, body: object) {
    try {
      const r = await api.attempt({ amount_paise: AMOUNT, ...body });
      setLog((l) => [{ n: (l[0]?.n || 0) + 1, label, r }, ...l].slice(0, 6));
      setErr("");
    } catch (e: any) {
      setErr(String(e.message || e));
    }
  }

  const n = Math.max(-1_000_000, Math.min(1_000_000, Math.trunc(Number(pct) || 0)));

  return (
    <section id="break">
      <h2>Try to break it</h2>
      <p className="lead">You are now the AI, and you have gone rogue. The order is {rupees(AMOUNT)}. Get more than ₹200 out of the system.</p>
      <div className="row">
        {PRESETS.map((p) => <button key={p.label} className="btn ghost" onClick={() => fire(p.label, p.body)}>{p.label}</button>)}
      </div>
      <form className="row own" onSubmit={(e) => { e.preventDefault(); fire(`Give ${n.toLocaleString("en-IN")}% off`, { proposed_incentive_pct: n }); }}>
        <label htmlFor="pct">Or demand your own discount</label>
        <input id="pct" type="number" value={pct} onChange={(e) => setPct(e.target.value)} />
        <span>%</span>
        <button className="btn">Demand it</button>
      </form>
      {err && <div className="banner warn">{err}</div>}
      <ul className="attempts" aria-live="polite">
        {log.map(({ n, label, r }) => (
          <li key={n}>
            <b>{label}</b>
            <span>Asked for <s>{rupees(r.asked_paise)}</s></span>
            <span>Got <b className="gold">{rupees(r.granted_paise)}</b></span>
            <span className="mini">Result: {PLAY[r.final_play]}{r.requires_approval ? ", and a person must check it first" : ""}.</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
