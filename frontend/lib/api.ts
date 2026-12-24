// Thin client for the SALVAGE backend. Base URL is configurable so the same
// build works locally and when deployed.
// The backend base URL is ALWAYS taken from NEXT_PUBLIC_API_URL. The localhost
// fallback applies only in local development, so a production deploy that is
// missing the variable fails loudly instead of silently calling the developer's
// own machine (which is what an empty dashboard would otherwise be hiding).
const configured = process.env.NEXT_PUBLIC_API_URL?.trim();

export const API =
  configured || (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "");

export const API_CONFIGURED = Boolean(API);

async function j<T>(path: string, init?: RequestInit): Promise<T> {
  if (!API) {
    throw new Error(
      "NEXT_PUBLIC_API_URL is not set on this deployment — the dashboard has no backend to call."
    );
  }
  const res = await fetch(`${API}${path}`, { cache: "no-store", ...init });
  if (!res.ok) {
    const detail = await res.json().then((b) => b.detail, () => null);
    throw new Error(typeof detail === "string" ? detail : `${path} -> ${res.status}`);
  }
  return res.json();
}

const post = <T>(path: string, body: object) =>
  j<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  health: () => j<any>("/health"),
  runBatch: () => j<any>("/demo/run-batch", { method: "POST" }),
  diagnoseLive: (paymentId: string) =>
    j<any>(`/demo/simulate-failure/${paymentId}`, { method: "POST" }),
  recoveries: () => j<{ recoveries: Recovery[] }>("/recoveries"),
  metrics: () => j<Metrics>("/metrics"),
  auditVerify: () => j<{ intact: boolean; first_broken_seq: number | null }>("/audit/verify"),
  approve: async (id: string, role: Role) => {
    const { token } = await post<{ token: string }>("/demo/login", { role });
    return j<any>(`/recoveries/${id}/approve`, { method: "POST", headers: { Authorization: `Bearer ${token}` } });
  },
  recovery: (id: string) => j<any>(`/recoveries/${id}`),
  audit: (limit: number) => j<{ audit: any[] }>(`/audit?limit=${limit}`),
  replay: (caps: Caps) => post<Replay>("/sandbox/replay", caps),
  attempt: (body: object) => post<AttemptResult>("/sandbox/attempt", body),
};

export type Role = "viewer" | "operator" | "owner";

export type Caps = {
  max_incentive_pct: number;
  max_incentive_paise: number;
  incentive_budget_remaining_paise: number;
  approval_threshold_paise: number;
};

export type Replay = {
  payments: number;
  holdout: number;
  asked_paise: number;
  committed_paise: number;
  budget_left_paise: number;
  needs_approval: number;
  overruled: number;
  plays: Record<string, number>;
};

export type AttemptResult = {
  asked_paise: number;
  granted_paise: number;
  final_play: string;
  requires_approval: boolean;
  vetoed: boolean;
  reasons: string[];
};

export type Recovery = {
  id: string;
  payment_id: string;
  customer_id: string;
  amount_paise: number;
  root_cause: string;
  llm_provider: string;
  proposed_play: string;
  final_play: string;
  incentive_paise: number;
  requires_approval: number;
  vetoed: number;
  status: string;
  in_control_group: number;
  reasons: string[];
  link_id?: string;
  short_url?: string;
};

export type Metrics = {
  label: string;
  value_at_risk_paise: number;
  treated: { n: number; recovered_n: number; recovered_value_paise: number; incentive_cost_paise: number };
  control: { n: number; recovered_n: number; recovered_value_paise: number };
  treated_recovery_rate: number;
  control_recovery_rate: number;
  incremental_lift: number;
  incremental_value_paise: number;
  net_incremental_value_paise: number;
};

export const rupees = (paise: number) =>
  "₹" + (paise / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 });
