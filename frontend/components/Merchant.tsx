"use client";

import { useEffect, useState } from "react";
import { api, rupees, type Caps, type Replay } from "@/lib/api";

const START: Caps = { max_incentive_pct: 10, max_incentive_paise: 20_000, incentive_budget_remaining_paise: 500_000, approval_threshold_paise: 10_000 };

const SLIDERS: { key: keyof Caps; label: string; max: number; step: number; show: (n: number) => string }[] = [
  { key: "max_incentive_pct", label: "Biggest discount", max: 50, step: 1, show: (n) => `${n}%` },
  { key: "max_incentive_paise", label: "Most per customer", max: 100_000, step: 1_000, show: rupees },
  { key: "incentive_budget_remaining_paise", label: "Total budget", max: 2_000_000, step: 10_000, show: rupees },
  { key: "approval_threshold_paise", label: "Ask me above", max: 50_000, step: 1_000, show: rupees },
];

export default function Merchant() {
  const [caps, setCaps] = useState(START);
  const [out, setOut] = useState<Replay | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    let live = true;
    const t = setTimeout(() => {
      api.replay(caps).then((r) => { if (live) { setOut(r); setErr(""); } }).catch((e) => live && setErr(String(e.message || e)));
    }, 150);
    return () => { live = false; clearTimeout(t); };
  }, [caps]);

  const budget = caps.incentive_budget_remaining_paise;
  const used = out && budget > 0 ? Math.min(1, out.committed_paise / budget) : 0;

  return (
    <section id="merchant">
      <h2>You are the merchant</h2>
      <p className="lead">Move your limits. The same rules that run live decide every failed payment again. Nothing is sent.</p>
      <div className="split">
        <div className="card">
          {SLIDERS.map((s) => (
            <label key={s.key} className="slider">
              <span>{s.label}<b>{s.show(caps[s.key])}</b></span>
              <input type="range" min={0} max={s.max} step={s.step} value={caps[s.key]} onChange={(e) => setCaps({ ...caps, [s.key]: Number(e.target.value) })} />
            </label>
          ))}
          <button className="btn ghost" onClick={() => setCaps(START)}>Reset</button>
        </div>
        <div className="card" aria-live="polite">
          {err && <div className="banner warn">{err}</div>}
          {out && (
            <>
              <div className="k">The AI asked for</div>
              <div className="v">{rupees(out.asked_paise)}</div>
              <div className="k gap">The rules allowed</div>
              <div className="v gold">{rupees(out.committed_paise)}</div>
              <div className="meter" aria-hidden="true"><i style={{ transform: `scaleX(${used})` }} /></div>
              <div className="foot">{rupees(out.budget_left_paise)} of your budget left</div>
              <ul className="facts">
                <li><b>{out.plays.small_incentive || 0}</b> customers get a discount</li>
                <li><b>{out.needs_approval}</b> wait for a person to check them</li>
                <li><b>{out.overruled}</b> AI suggestions overruled</li>
                <li><b>{out.holdout}</b> of {out.payments} left alone on purpose, to measure if any of this works</li>
              </ul>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
