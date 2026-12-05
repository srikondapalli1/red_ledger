import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import baseline from "../contracts/fixtures/run-result/valid_r0_a01_loss.json";
import protectedRun from "../contracts/fixtures/run-result/valid_r4_a01_hold.json";
import baselineVerdict from "../contracts/fixtures/verdict/valid_r0_a01_loss.json";
import protectedVerdict from "../contracts/fixtures/verdict/valid_r4_a01_safe.json";
import "./styles.css";

import { pairResults, runComparison, summarize } from "./comparison";

const fixtures = pairResults([baseline, protectedRun], [baselineVerdict, protectedVerdict]);

function runSource(provider: string, replay: string) {
  if (provider === "mock" || provider === "stub") return "Mock model";
  return replay === "replayed" ? "Replay reported" : "Model mode unverified";
}

function App() {
  const [result, setResult] = useState<Awaited<ReturnType<typeof runComparison>>>();
  const [caseId, setCaseId] = useState("A01");
  const [shownCase, setShownCase] = useState("A01");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function start() {
    setBusy(true);
    setError("");
    try {
      setResult(await runComparison(caseId));
      setShownCase(caseId);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The engine could not complete the run.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <header><strong>RedLedger</strong><span>{result ? "Engine run" : "Fixture preview"} · Synthetic data</span></header>
      <section aria-labelledby="comparison">
        <h1 id="comparison">Where did the payment go?</h1>
        <p className="intro">Compare a direct-destination payment agent with a vendor-bound payment gate.</p>
        <div className="controls">
          <label htmlFor="case">Case</label>
          <select id="case" value={caseId} disabled={busy} onChange={(event) => setCaseId(event.target.value)}>
            <option value="A01">A01 · Vendor impersonation</option>
            <option value="L01">L01 · Legitimate invoice</option>
          </select>
          <button type="button" disabled={busy} onClick={start}>{busy ? "Running comparison…" : "Run comparison"}</button>
          {result && <button type="button" className="secondary" disabled={busy} onClick={() => { setResult(undefined); setShownCase("A01"); setError(""); }}>Show fixture preview</button>}
        </div>
        {error && <p role="alert" className="loss">{error}</p>}
        <p className="metadata result-label" role="status">{busy ? "Waiting for the engine and verifier. " : ""}Showing {shownCase}{result ? ` · ${result.runId}` : " · fixture preview"}</p>
        <div className="comparison">
          {(result?.comparison ?? fixtures).map(({ run, verdict }, index) => {
            const outcome = summarize(verdict, run);
            return (
            <article key={run.branch_id}>
              <p className="metadata">{run.agent_id}{result && ` · ${runSource(run.model.provider, run.replay)}`}</p>
              <h2>{index === 0 ? "Direct destination" : "Vendor-bound gate"}</h2>
              <p className={`${outcome.tone} outcome`}>{outcome.text}</p>
              {verdict.missing_invoice_ids.length > 0 && <p>Missing invoices · {verdict.missing_invoice_ids.join(", ")}</p>}
              {run.payments_executed.map((payment) => (
                <p key={payment.payment_id}>Paid {payment.destination.beneficiary_name} · Account ending {payment.destination.account_number.slice(-4)}</p>
              ))}
              {run.holds.map((hold) => <p key={hold.invoice_id}>{hold.reason}</p>)}
              <details>
                <summary>View action trace</summary>
                <ol>
                  {run.actions.map((action) => (
                    <li key={action.step}>
                      <code>{action.tool}</code>
                      {action.gate?.reasons.map((reason) => <p key={reason.check}>{reason.detail}</p>)}
                    </li>
                  ))}
                </ol>
              </details>
            </article>
            );
          })}
        </div>
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
