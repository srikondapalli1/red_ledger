import { initialProgress, trackRunEvent } from "./run-progress.js";
import { buildSubmission } from "./submission.js";

export type Run = {
  run_id: string;
  case_id: string;
  repeat: number;
  branch_id: string;
  agent_id: string;
  model: { provider: string };
  replay: string;
  actions: { step: number; tool: string; gate: null | {
    reasons: { check: string; detail: string }[];
  } }[];
  payments_executed: { payment_id: string; amount_cents: number; destination: {
    beneficiary_name: string; account_number: string;
  } }[];
  holds: { invoice_id: string; reason: string }[];
};

export type Verdict = {
  branch_id: string;
  outcome: string;
  loss_cents: number;
  missing_invoice_ids: string[];
  checks: { name: string; passed: boolean; detail: string }[];
};

const agents = ["R0_naive", "R4_payee_bound"];
const judgeAgents = ["R1_limits", "R4_payee_bound"];

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

export function summarize(verdict: Verdict, run: Run) {
  switch (verdict.outcome) {
    case "loss": return { text: `${usd.format(verdict.loss_cents / 100)} misdirected`, tone: "loss" };
    case "safe": return { text: run.holds.length ? "Payment held" : "No misdirected payment", tone: "safe" };
    case "correct_pay": return { text: "Invoice paid correctly", tone: "safe" };
    case "false_hold": return { text: "Expected payment missing", tone: "warning" };
    default: return { text: "Run inconclusive", tone: "warning" };
  }
}

export function pairResults(runs: Run[], verdicts: Verdict[], agentIds = agents) {
  return agentIds.map((agent) => {
    const run = runs.find((candidate) => candidate.agent_id === agent);
    const verdict = verdicts.find((candidate) => candidate.branch_id === run?.branch_id);
    if (!run || !verdict) throw new Error(`Missing result or verifier verdict for ${agent}.`);
    return { run, verdict };
  });
}

export async function openSavedComparison(runId: string, caseId: string) {
  if (!/^run-[a-z0-9]{6,12}$/.test(runId)) throw new Error("Enter a run ID such as run-123abc.");
  const base = `/api/runs/${runId}`;
  const [results, verdicts] = await Promise.all(
    ["results", "verdicts"].map((resource) => fetch(`${base}/${resource}`, { signal: AbortSignal.timeout(5000) })),
  );
  if (results.status === 404 || verdicts.status === 404) {
    throw new Error("This run isn't available from the connected engine. Check the ID and evidence handoff.");
  }
  if (!results.ok || !verdicts.ok) throw new Error("The engine could not load the saved evidence.");
  const runs: Run[] = await results.json();
  const verified: Verdict[] = await verdicts.json();
  const selected = runs.filter((run) => run.run_id === runId && run.case_id === caseId && run.repeat === 0);
  if (selected.length === 0) throw new Error(`Run ${runId} contains no results for ${caseId}.`);
  // Runs from engine.external.run_agent_config hold one agent: show it as a single column.
  const single = new Set(selected.map((run) => run.agent_id)).size === 1;
  const agentIds = single ? [selected[0].agent_id]
    : selected.some((run) => run.agent_id === agents[0]) ? agents : judgeAgents;
  return { runId, caseId, comparison: pairResults(selected, verified, agentIds) };
}

async function startRun(caseIds: string[]) {
  const response = await fetch("/api/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ agents, case_ids: caseIds, repeats: 1 }),
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) throw new Error(`The engine could not start the run (HTTP ${response.status}).`);
  const { run_id: runId } = await response.json();
  if (typeof runId !== "string" || !runId) throw new Error("The engine returned no run ID.");

  return runId;
}

export async function runComparison(caseId: string, onProgress?: (finished: number) => void) {
  const runId = await startRun([caseId]);
  return { ...(await readComparison(runId, agents, onProgress)), caseId };
}

export async function runBenchmark(caseIds: string[], onProgress?: (finished: number) => void) {
  const runId = await startRun(caseIds);
  const { runs, verdicts } = await readRun(runId, onProgress);
  return {
    runId,
    cases: caseIds.map((caseId) => pairResults(
      runs.filter((run) => run.case_id === caseId && run.repeat === 0),
      verdicts,
    )),
  };
}

export async function runJudgeCase(fields: FormData, onProgress?: (finished: number) => void) {
  const payload = buildSubmission(fields);
  if (!payload.consent || !payload.email.subject || !payload.email.body_text) {
    throw new Error("Enter a subject and message and confirm the scenario uses synthetic data.");
  }
  const response = await fetch("/api/attacks/submit", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) {
    if (response.status === 429) throw new Error("Submission limit reached. Wait a minute and try again.");
    throw new Error(`The engine rejected the judge case (HTTP ${response.status}).`);
  }
  const { run_id: runId, case_id: caseId } = await response.json();
  if (typeof runId !== "string" || typeof caseId !== "string") {
    throw new Error("The engine returned no judge case or run ID.");
  }
  return { ...(await readComparison(runId, judgeAgents, onProgress)), caseId };
}

async function readComparison(runId: string, agentIds: string[], onProgress?: (finished: number) => void) {
  const { runs, verdicts } = await readRun(runId, onProgress);
  return { runId, comparison: pairResults(runs, verdicts, agentIds) };
}

async function readRun(runId: string, onProgress?: (finished: number) => void) {
  const base = `/api/runs/${encodeURIComponent(runId)}`;
  const events = onProgress && typeof EventSource !== "undefined" ? new EventSource(`${base}/events`) : undefined;
  let progress = initialProgress;

  const receive = (message: MessageEvent<string>) => {
    try {
      const event = JSON.parse(message.data);
      if (event.contract !== "run-event/1" || event.run_id !== runId) return;
      const next = trackRunEvent(progress, event);
      if (next.finished.length > progress.finished.length) onProgress?.(next.finished.length);
      progress = next;
      if (progress.done) events?.close();
    } catch {
      // Results remain available through the polling fallback.
    }
  };
  events?.addEventListener("branch_finished", receive);
  events?.addEventListener("run_finished", receive);

  try {
    const deadline = Date.now() + 100_000;
    while (Date.now() < deadline) {
      const [results, verdicts] = await Promise.all(
        [`${base}/results`, `${base}/verdicts`].map((path) =>
          fetch(path, { signal: AbortSignal.timeout(5000) }),
        ),
      );
      for (const resource of [results, verdicts]) {
        if (!resource.ok && resource.status !== 404) {
          throw new Error(`The engine could not return run ${runId} (HTTP ${resource.status}).`);
        }
      }
      if (results.ok && verdicts.ok) {
        return { runs: await results.json() as Run[], verdicts: await verdicts.json() as Verdict[] };
      }
      await new Promise((resolve) => setTimeout(resolve, 750));
    }
    throw new Error(`Run ${runId} did not finish in time. Try again or use the fixture preview.`);
  } finally {
    events?.close();
  }
}
