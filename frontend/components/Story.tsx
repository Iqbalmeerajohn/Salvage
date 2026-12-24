"use client";

import { useEffect, useState } from "react";
import { api, rupees, type Role } from "@/lib/api";

// Every sentence below is built from the audit rows the backend actually wrote
// for this payment. Nothing is scripted except the plain-English wording.

const CASES = [
  { id: "evt_pay_hero_recover", title: "The loyal customer", hook: "18 orders. Dropped off at the OTP step." },
  { id: "evt_pay_hero_refuse", title: "The discount hunter", hook: "Already had 2 discounts this month." },
  { id: "evt_pay_hero_bankdown", title: "The bank is down", hook: "Nothing wrong with the customer." },
];

const CAUSE: Record<string, string> = {
  insufficient_funds: "not enough balance",
  otp_drop: "the customer left at the OTP step",
  bank_downtime: "the bank was down",
  risk_block: "it was blocked as risky",
  expired_instrument: "the card had expired",
  unknown: "the reason is unclear",
};

export const PLAY: Record<string, string> = {
  retry_same_rail: "ask them to try again",
  switch_rail: "suggest another way to pay",
  nudge_no_incentive: "send a reminder, no discount",
  small_incentive: "offer a small discount",
  do_nothing: "leave them alone",
};

type Step = { who: "Customer" | "AI" | "Rules" | "Human" | "System"; title: string; text: string; tone?: "stop" | "go" };

function toSteps(d: any): Step[] {
  const row = (stage: string) => {
    const a = d.audit.find((x: any) => x.stage === stage);
    return a ? JSON.parse(a.detail_json) : null;
  };
  const seen = row("OBSERVE");
  const ai = row("REASON");
  const rule = row("POLICY");
  const link = row("EXECUTE");
  const f = seen.features;
  const wantsMoney = ai.proposed_play === "small_incentive";

  const steps: Step[] = [
    { who: "Customer", title: "A payment fails", text: `${rupees(f.amount_paise)} by ${f.method.toUpperCase()}. This customer has ${f.orders_count} past orders and ${f.incentives_last_30d} discounts in the last 30 days.` },
    { who: "AI", title: "The AI works out why", text: `Its answer: ${CAUSE[ai.root_cause]}. (${ai.provider === "mock" ? "Built-in rules stood in for the AI model here" : `Model: ${ai.model}`}.)` },
    { who: "AI", title: "The AI suggests a move", text: `It wants to ${PLAY[ai.proposed_play]}${wantsMoney ? ` of ${ai.proposed_incentive_pct}%` : ""}. It can only suggest. It cannot spend.` },
    {
      who: "Rules",
      title: rule.vetoed ? "The rules say no" : "The rules decide the money",
      text: rule.vetoed
        ? `Overruled: ${PLAY[rule.final_play]}. Reason on file: "${rule.reasons[0]}".`
        : rule.incentive_paise > 0
          ? `Allowed: ${rupees(rule.incentive_paise)} off, inside every limit the merchant set.`
          : `Allowed: ${PLAY[rule.final_play]}. Money spent: ₹0.`,
      tone: rule.vetoed ? "stop" : "go",
    },
  ];

  if (rule.requires_approval) {
    const waiting = d.status === "awaiting_approval";
    steps.push({ who: "Human", title: waiting ? "A person has to agree" : "A person agreed", text: waiting ? "This is above the approval limit, so nothing goes out until someone with the right role approves it." : `Approved by the ${row("APPROVED")?.approved_by ?? "merchant"}. That name is in the log.`, tone: waiting ? "stop" : "go" });
  }
  if (link) {
    steps.push({ who: "System", title: "One payment link is created", text: `For ${rupees(link.amount_paise)}. Even if the server crashes and retries, the customer gets one link, never two.${link.provider === "mock" ? " (Demo link, no real money.)" : " (Razorpay test mode.)"}`, tone: "go" });
  } else if (d.status !== "awaiting_approval") {
    steps.push({ who: "System", title: "Nothing is sent", text: "Doing nothing is a real decision here, and it is recorded like any other.", tone: "stop" });
  }
  const last = d.audit[d.audit.length - 1];
  steps.push({ who: "System", title: "The record is sealed", text: `${d.audit.length} log entries, each locked to the one before it. Latest seal: ${last.this_hash.slice(0, 12)}…` });
  return steps;
}

export default function Story({ ready, version }: { ready: boolean; version: number }) {
  const [pick, setPick] = useState(0);
  const [data, setData] = useState<any>(null);
  const [shown, setShown] = useState(1);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const id = CASES[pick].id;

  useEffect(() => {
    if (!ready) return;
    let live = true;
    setErr("");
    api.recovery(id).then((d) => live && setData(d)).catch((e) => live && setErr(String(e.message || e)));
    return () => { live = false; };
  }, [id, ready, version]);

  const steps = data?.id === id ? toSteps(data) : [];

  async function approve(role: Role) {
    setBusy(true);
    setErr("");
    try {
      await api.approve(id, role);
      setData(await api.recovery(id));
      setShown(99);
    } catch (e: any) {
      setErr(String(e.message || e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section id="story">
      <h2>Follow one failed payment</h2>
      <p className="lead">Pick a customer. Step through what the system did, and who made each call.</p>
      <div className="cases" role="tablist" aria-label="Customer">
        {CASES.map((c, i) => (
          <button key={c.id} role="tab" aria-selected={i === pick} className="case" onClick={() => { setPick(i); setShown(1); }}>
            <b>{c.title}</b>
            <span>{c.hook}</span>
          </button>
        ))}
      </div>
      <ol className="steps" aria-live="polite">
        {steps.slice(0, shown).map((s, i) => (
          <li key={`${id}-${i}`} className={`step ${s.tone || ""}`}>
            <span className={`who ${s.who.toLowerCase()}`}>{s.who}</span>
            <div><b>{s.title}</b><p>{s.text}</p></div>
          </li>
        ))}
      </ol>
      {err && <div className="banner warn" role="alert">Server said no: {err}</div>}
      <div className="row" style={{ marginTop: 12 }}>
        {steps.length > 0 && shown < steps.length && (
          <>
            <button className="btn" onClick={() => setShown(shown + 1)}>Next step</button>
            <button className="btn ghost" onClick={() => setShown(99)}>Show all</button>
          </>
        )}
        {data?.id === id && data.status === "awaiting_approval" && shown >= steps.length && (
          <>
            <span className="mini">Approve it as:</span>
            {(["viewer", "operator", "owner"] as Role[]).map((r) => (
              <button key={r} className="btn ghost" onClick={() => approve(r)} disabled={busy}>{r[0].toUpperCase() + r.slice(1)}</button>
            ))}
          </>
        )}
      </div>
    </section>
  );
}
