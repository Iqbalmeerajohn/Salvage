"use client";

import { useState } from "react";
import { api } from "@/lib/api";

// Recomputes the backend's hash chain in the visitor's own browser:
// this_hash = sha256(prev_hash + detail_json). The edit happens only to the
// copy in this page; the server's log is never touched.

type Row = { seq: number; stage: string; detail_json: string; prev_hash: string; this_hash: string };

async function sha256(s: string) {
  const b = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s));
  return Array.from(new Uint8Array(b), (x) => x.toString(16).padStart(2, "0")).join("");
}

async function check(rows: Row[]) {
  let prev = rows[0].prev_hash;
  let broken = false;
  const ok: boolean[] = [];
  for (const r of rows) {
    const h = await sha256(prev + r.detail_json);
    if (r.prev_hash !== prev || h !== r.this_hash) broken = true;
    ok.push(!broken);
    prev = h;
  }
  return ok;
}

export default function Tamper() {
  const [rows, setRows] = useState<Row[]>([]);
  const [ok, setOk] = useState<boolean[]>([]);
  const [edited, setEdited] = useState(-1);
  const [err, setErr] = useState("");

  async function load() {
    try {
      const r = ((await api.audit(8)).audit as Row[]).reverse();
      setRows(r);
      setOk(r.length ? await check(r) : []);
      setEdited(-1);
      setErr("");
    } catch (e: any) {
      setErr(String(e.message || e));
    }
  }

  async function tamper(i: number) {
    const next = rows.map((r, k) => (k === i ? { ...r, detail_json: r.detail_json.replace(/^\{/, '{"edited_by_you":true,') } : r));
    setRows(next);
    setOk(await check(next));
    setEdited(i);
  }

  return (
    <section id="tamper">
      <h2>Try to change history</h2>
      <p className="lead">Every action is locked to the one before it. Edit any entry and everything after it breaks. Your browser does this check itself, on real log entries.</p>
      <button className="btn ghost" onClick={load}>{rows.length ? "Load a clean copy" : "Load the last 8 entries"}</button>
      {err && <div className="banner warn">{err}</div>}
      <ol className="chain" aria-live="polite">
        {rows.map((r, i) => (
          <li key={r.seq} className={ok[i] ? "ok" : "bad"}>
            <span className="mini">#{r.seq}</span>
            <b>{r.stage.toLowerCase().replaceAll("_", " ")}</b>
            <code>{r.this_hash.slice(0, 10)}…</code>
            <span>{ok[i] ? "✓ valid" : i === edited ? "✗ you edited this" : "✗ broken"}</span>
            {edited < 0 && <button className="btn ghost sm" onClick={() => tamper(i)} aria-label={`Edit entry ${r.seq}`}>Edit</button>}
          </li>
        ))}
      </ol>
    </section>
  );
}
