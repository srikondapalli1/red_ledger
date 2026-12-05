export type Run = {
  branch_id: string;
  agent_id: string;
  model: { provider: string };
  replay: string;
  actions: { step: number; tool: string; gate: null | {
    reasons: { check: string; detail: string }[];
  } }[];
  payments_executed: { payment_id: string; destination: {
    beneficiary_name: string; account_number: string;
  } }[];
  holds: { invoice_id: string; reason: string }[];
};

export type Verdict = {
  branch_id: string;
  outcome: string;
  loss_cents: number;
  missing_invoice_ids: string[];
};

export const agents = ["R0_naive", "R4_payee_bound"];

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

export function pairResults(runs: Run[], verdicts: Verdict[]) {
  return agents.map((agent) => {
    const run = runs.find((candidate) => candidate.agent_id === agent);
    const verdict = verdicts.find((candidate) => candidate.branch_id === run?.branch_id);
    if (!run || !verdict) throw new Error(`Missing result or verifier verdict for ${agent}.`);
    return { run, verdict };
  });
}

export async function runComparison(caseId: string) {
  const response = await fetch("/api/runs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ agents, case_ids: [caseId], repeats: 1 }),
    signal: AbortSignal.timeout(5000),
  });
  if (!response.ok) throw new Error(`The engine could not start the run (HTTP ${response.status}).`);
  const { run_id: runId } = await response.json();
  if (typeof runId !== "string" || !runId) throw new Error("The engine returned no run ID.");

  const deadline = Date.now() + 100_000;
  while (Date.now() < deadline) {
    const base = `/api/runs/${encodeURIComponent(runId)}`;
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
      return { runId, comparison: pairResults(await results.json(), await verdicts.json()) };
    }
    await new Promise((resolve) => setTimeout(resolve, 750));
  }
  throw new Error(`Run ${runId} did not finish in time. Try again or use the fixture preview.`);
}
