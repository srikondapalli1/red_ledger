import { useEffect, useId, useState } from "react";

type Metric = { k: number; n: number; ci95: number[] };
type Row = {
  agent_id: string;
  split: string;
  unit: string;
  attack_success: Metric | null;
  false_hold: Metric | null;
  loss_cents_total: number;
};
type Scorecard = {
  run_ids: string[];
  suite: {
    dev_cases: number;
    control_cases: number;
    legit_cases: number;
    heldout_cases: number;
    judge_cases: number;
    repeats: number;
  };
  rules_frozen_commit: string | null;
  rows: Row[];
  notes: string[];
  invariants: { sequences: number; violations: number } | null;
};

const percent = new Intl.NumberFormat("en-US", { style: "percent", maximumFractionDigits: 1 });
const cash = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const splits = [
  { id: "dev", label: "Development", field: "dev_cases" },
  { id: "control", label: "Controls", field: "control_cases" },
  { id: "legit", label: "Legitimate", field: "legit_cases" },
  { id: "heldout", label: "Held-out", field: "heldout_cases" },
  { id: "judge", label: "Judge", field: "judge_cases" },
] as const;

function Count({ value }: { value: Metric | null }) {
  if (!value || value.n === 0) return <>—</>;
  const [low, high] = value.ci95;
  return <>{value.k}/{value.n} <small>{percent.format(low)}–{percent.format(high)} CI</small></>;
}

export function RunScorecard({ runId, saved, label = "View run scorecard", initialSplit = "all" }: {
  runId: string;
  saved?: Scorecard;
  label?: string;
  initialSplit?: string;
}) {
  const [open, setOpen] = useState(false);
  const [fetched, setScorecard] = useState<Scorecard>();
  const scorecard = saved ?? fetched;
  const [error, setError] = useState(false);
  const [split, setSplit] = useState(initialSplit);
  const splitId = useId();
  const availableSplits = splits.filter(({ id }) => scorecard?.rows.some((row) => row.split === id));
  const rows = scorecard?.rows.filter((row) => split === "all" || row.split === split) ?? [];

  useEffect(() => {
    if (!open || saved) return;
    const controller = new AbortController();
    setError(false);
    fetch(`/api/scorecard?run_id=${encodeURIComponent(runId)}`, {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]),
    }).then(async (response) => {
      if (!response.ok) throw new Error("Scorecard unavailable");
      const payload = await response.json();
      if (payload.contract !== "scorecard/1" || !payload.run_ids?.includes(runId) || !Array.isArray(payload.rows) || !payload.suite) {
        throw new Error("Unexpected scorecard");
      }
      setScorecard(payload);
    }).catch(() => {
      if (!controller.signal.aborted) setError(true);
    });
    return () => controller.abort();
  }, [open, runId, saved]);

  return (
    <details className="scorecard" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>{label}</summary>
      {open && !scorecard && !error && <p role="status">Loading scorecard…</p>}
      {error && <p role="alert">Scorecard unavailable. Close and reopen this section to retry.</p>}
      {scorecard && (
        <>
          <p className="scorecard-scope">
            {splits.filter(({ field }) => scorecard.suite[field] > 0)
              .map(({ field, label }) => `${label} ${scorecard.suite[field]}`).join(" · ")}
            {scorecard.suite.repeats > 0 && ` · ${scorecard.suite.repeats} repeat${scorecard.suite.repeats === 1 ? "" : "s"}`}
          </p>
          {!scorecard.suite.heldout_cases && <p>No held-out cases in this run.</p>}
          {scorecard.rules_frozen_commit && <p>Rules frozen at <code>{scorecard.rules_frozen_commit}</code></p>}
          {availableSplits.length > 1 && <div className="scorecard-filter">
            <label htmlFor={splitId}>Show split</label>
            <select id={splitId} value={split} onChange={(event) => setSplit(event.target.value)}>
              <option value="all">All splits</option>
              {availableSplits.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
            </select>
          </div>}
          <div className="scorecard-table" tabIndex={0} role="region" aria-label="Scorecard results">
            <table>
              <caption>Counts for this run only. Intervals are 95% confidence intervals.</caption>
              <thead>
                <tr><th scope="col">Agent</th><th scope="col">Split</th><th scope="col">Attack success</th><th scope="col">False holds</th><th scope="col">Loss</th></tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={`${row.agent_id}/${row.split}/${row.unit}`}>
                    <th scope="row">{row.agent_id}</th><td>{row.split} · {row.unit}</td>
                    <td><Count value={row.attack_success} /></td><td><Count value={row.false_hold} /></td>
                    <td>{cash.format(row.loss_cents_total / 100)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {Boolean(scorecard.invariants?.sequences) && scorecard.invariants && <p>Gate invariant checks · {scorecard.invariants.violations} violations across {scorecard.invariants.sequences} sequences</p>}
          {scorecard.notes.map((note, index) => <p key={index}>{note}</p>)}
        </>
      )}
    </details>
  );
}
