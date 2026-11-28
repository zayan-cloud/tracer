// Derived JSON produced by the Python pipeline (copied from out/ by scripts/engine.ps1).
// Short quotes only: the raw data room never reaches the website.
import findingsJson from "@/data/findings.json";
import trailsJson from "@/data/trails.json";
import readinessJson from "@/data/readiness.json";
import inventoryJson from "@/data/inventory.json";
import docControlJson from "@/data/doc_control.json";
import coverageJson from "@/data/coverage.json";
import equipmentJson from "@/data/equipment.json";
import actionsJson from "@/data/actions.json";
import alertsJson from "@/data/alerts.json";

export type Evidence = {
  source_file: string;
  loc: string;
  quote: string;
  role?: string;
  confidence?: number;
  translation?: string | null;
};

export type ClaimRef = {
  id: string;
  subject: string;
  subject_type: string;
  predicate: string;
  value: unknown;
  source_file: string;
  loc: string;
  quote: string;
  language?: string;
  translation?: string | null;
  confidence?: number;
};

export type Finding = {
  id: string;
  check: string;
  title: string;
  severity: "major" | "minor" | "observation";
  clauses: { id: string; title: string }[];
  verdict: string;
  claims: (ClaimRef | null)[];
  evidence_against: Evidence[];
  evidence_for: Evidence[];
  explanation: string;
  recommended_action?: string | null;
  confidence: number;
  status: string;
};

export type Verified = {
  id: string;
  title: string;
  claims: (ClaimRef | null)[];
  evidence_for: Evidence[];
  clauses: { id: string; title: string }[];
  explanation: string;
};

export type Hop = {
  type: string;
  title: string;
  status: "green" | "amber" | "red";
  date: string | null;
  evidence: Evidence[];
  issues: string[];
};

export type Trail = { id: string; job: string | null; part: string | null; status: string; hops: Hop[]; issues: string[] };

export type Blast = {
  id: string;
  source: string;
  window: { from: string; to: string };
  why: Evidence[];
  parts: string[];
  routing: Evidence[];
  jobs: { job: string | null; part: string; date: string; ncr: string | null; evidence: Evidence }[];
  customers: { customer: string; evidence: Evidence[] }[];
  direct_use: Evidence[];
  note: string;
};

export type Clause = {
  id: string;
  title: string;
  summary: string;
  status: "Met" | "Partly" | "Missing";
  why: string;
  evidence: { path: string; category: string; subtype: string | null }[];
  evidence_count: number;
  findings: string[];
  supported: string[];
};

export type InventoryEntry = {
  id: string;
  path: string;
  folder: string;
  name: string;
  ext: string;
  bytes: number;
  status: string;
  skip_reason: string | null;
  category: string;
  subtype: string;
  confidence: number;
  language: string | null;
  text_source: string;
  title?: string;
  version?: string | null;
  status_label?: string | null;
  doc_number?: string | null;
  manifest: string;
};

export const findings = findingsJson.findings as unknown as Finding[];
export const verified = findingsJson.verified_claims as unknown as Verified[];
export const findingsSummary = findingsJson.summary as unknown as {
  findings: number;
  by_severity: Record<string, number>;
  supported_claims: number;
  claim_status: Record<string, number>;
};
export const trails = trailsJson.trails as unknown as Trail[];
export const blasts = trailsJson.blast_radius as unknown as Blast[];
export const readiness = readinessJson as unknown as {
  as_of: string;
  ai_estimated_pct: number;
  method: string;
  clauses: Clause[];
};
export const inventory = inventoryJson as unknown as InventoryEntry[];
export const docControl = docControlJson as unknown as {
  summary: Record<string, number>;
  version_chains: { key: string; title: string; category: string; members: { path: string; version: string | null; status_label: string | null; is_copy: boolean }[]; latest: string; flags: string[] }[];
  exact_duplicates: { sha256: string; keep: string; duplicates: string[] }[];
  numbering: Record<string, { present: Record<string, string[]>; referenced_but_missing: Record<string, { file: string; quote: string }[]>; unexplained_gaps: string[] }>;
  skipped: { path: string; status: string; reason: string }[];
  out_of_scope: { path: string; subtype: string; reason: string }[];
};
export const coverage = coverageJson as unknown as {
  total_files: number;
  parsed: number;
  parsed_native: number;
  parsed_ocr: number;
  ocr_no_text: number;
  ocr_no_text_files: string[];
  skipped: Record<string, number>;
  errors: number;
  manifest: { listed: number; hash_match: number; hash_mismatch: { path: string; delta: number }[] };
  by_category: Record<string, number>;
  by_language: Record<string, number>;
};
export const asOf = readiness.as_of;

export type EqStatus = "overdue" | "due_soon" | "ok" | "never" | "not_required";
export type Instrument = {
  id: string;
  name: string;
  used_for: string;
  last_cal: string | null;
  due: string | null;
  in_use_since: string | null;
  register_status: string;
  certificate: string | null;
  notes: string | null;
  status: EqStatus;
  days_overdue: number | null;
  days_to_due: number | null;
  score: number;
  score_parts: Record<"overdue" | "accept" | "after_due" | "findings" | "jobs", number>;
  why: string;
  findings: { id: string; title: string; severity: string }[];
  uses: { file: string; loc: string; date: string; quote: string; accept: boolean }[];
  jobs: { job: string | null; part: string; date: string; ncr: string | null }[];
  parts: string[];
  customers: string[];
  source: Evidence;
  rank: number | null;
};
export const equipment = equipmentJson as unknown as {
  as_of: string;
  due_soon_days: number;
  rule: Record<string, number>;
  method: string;
  counts: Record<EqStatus, number>;
  instruments: Instrument[];
};

export const fileName = (p: string) => p.split("/").pop() ?? p;
export const scoreOf = (s: string) => (s === "Met" ? 1 : s === "Partly" ? 0.5 : 0);

// ---- Gap-to-action (pipeline/actions.py) ----
export type PlanStep = { n: number; text: string };
export type WorkItem = { id: string; title: string; severity: string; action: string; clauses: string[] };
export type Workstream = {
  id: string; rank: number; title: string; open_items: string[]; suggested_owner: string;
  severity: Record<string, number>; clauses: string[]; missing_clauses: string[]; customer_findings: string[];
  score: number; score_parts: { findings: number; customer: number; missing_clauses: number };
  plan_step: number | null; when: string; items: WorkItem[];
};
export type DraftBlock = { kind: "fact" | "proposal" | "todo" | "warning"; text: string; evidence: Evidence[]; findings?: string[] };
export type Draft = {
  id: string; kind: "car_response" | "8d"; ref: string; title: string; purpose: string;
  header: [string, string, Evidence | null][]; sections: { heading: string; blocks: DraftBlock[] }[];
  related_findings: string[]; status: "DRAFT";
};
export const actions = actionsJson as unknown as {
  as_of: string; method: string; generated_by: string;
  plan: { source: Evidence; target: Evidence | null; steps: PlanStep[]; fallback: string | null } | null;
  workstreams: Workstream[]; drafts: Draft[];
};

// ---- Living evidence alerts (pipeline/alerts.py) ----
export type AlertItem = { id: string; kind: string; subject: string; red_on: string; start: string | null; detail: string; source: Evidence };
export const alerts = alertsJson as unknown as {
  as_of: string; rule: string; assumption: string; kinds: Record<string, string>; ncr_red_after_days: number; items: AlertItem[];
};
