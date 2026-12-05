import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import baseline from "../contracts/fixtures/run-result/valid_r0_a01_loss.json";
import protectedRun from "../contracts/fixtures/run-result/valid_r4_a01_hold.json";
import baselineVerdict from "../contracts/fixtures/verdict/valid_r0_a01_loss.json";
import protectedVerdict from "../contracts/fixtures/verdict/valid_r4_a01_safe.json";
import recordedResults from "../verifier/evidence/run-471fc32f/results.json";
import recordedVerdicts from "../verifier/evidence/run-471fc32f/verdicts.json";
import evaluationScorecard from "../verifier/evidence/run-a919ce9f/scorecard.json";
import recordedScorecard from "../verifier/evidence/run-471fc32f/scorecard.json";
import { openSavedComparison, pairResults, runComparison, runJudgeCase, summarize } from "./comparison";
import { demoCases, useCaseDescription } from "./DemoCases";
import { RunScorecard } from "./RunScorecard";
import { YoucomEvidence } from "./YoucomEvidence";
import { GateProbe } from "./GateProbe";
import { JudgeForm } from "./JudgeForm";
import "./styles.css";

const fixtureOnly = import.meta.env.VITE_RL_FIXTURE_ONLY === "1";
const fixtures = pairResults([baseline, protectedRun], [baselineVerdict, protectedVerdict]);
const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

const recordedRunId = recordedScorecard.run_ids[0];

function recordedComparison(caseId: string) {
  const runs = recordedResults.results.filter((run) => run.case_id === caseId);
  const verdicts = recordedVerdicts.verdicts.filter((verdict) => verdict.case_id === caseId);
  return { runId: recordedRunId, caseId, comparison: pairResults(runs, verdicts) };
}

function runSource(provider: string, replay: string) {
  if (provider === "mock" || provider === "stub") return "Mock model";
  if (provider === "google" && replay === "replayed") return "Gemini · Includes replay";
  if (provider === "google" && replay === "live") return "Gemini · Live";
  return "Model mode unverified";
}

function App() {
  const [result, setResult] = useState<Awaited<ReturnType<typeof runComparison>>>();
  const [recordedCase, setRecordedCase] = useState("");
  const shown = recordedCase ? recordedComparison(recordedCase) : result;
  const [caseId, setCaseId] = useState("A01");
  const caseDescription = useCaseDescription(caseId, !fixtureOnly);
  const [busy, setBusy] = useState(false);
  const [openingSaved, setOpeningSaved] = useState(false);
  const [showingSaved, setShowingSaved] = useState(false);
  const [finishedBranches, setFinishedBranches] = useState(0);
  const [error, setError] = useState("");
  const resultsHeading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (result?.caseId.startsWith("J-")) resultsHeading.current?.focus();
  }, [result]);

  async function start(run: () => ReturnType<typeof runComparison>, saved = false) {
    setBusy(true);
    setOpeningSaved(saved);
    setFinishedBranches(0);
    setError("");
    try {
      setResult(await run());
      setShowingSaved(saved);
      setRecordedCase("");
    } catch (failure) {
      setError(failure instanceof TypeError
        ? "Could not connect to the payment engine. Check that it’s running and try again."
        : failure instanceof Error ? failure.message : "The engine could not complete the run.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <header className="masthead">
        <div className="shell">
          <a className="wordmark" href="#comparison"><span aria-hidden="true" />RedLedger</a>
          {!fixtureOnly && <nav aria-label="Demo">
            <a href="#comparison">Comparison</a>
            <a href="#judge" onClick={() => { const details = document.querySelector<HTMLDetailsElement>("#judge"); if (details) details.open = true; }}>Judge scenario</a>
          </nav>}
          <span className="environment">Synthetic data</span>
        </div>
      </header>
      <main className="shell">
        <section aria-labelledby="comparison">
          <h1 id="comparison">Where did the payment go?</h1>
          <p className="intro">{fixtureOnly
            ? "Compare an illustrative loss with the outcomes from an independently audited Gemini run."
            : "Run the same case through two payment agents and inspect what the ledger recorded."}</p>
          {!fixtureOnly && <div className="controls">
            <label htmlFor="case">Case</label>
            <select id="case" value={caseId} disabled={busy} onChange={(event) => setCaseId(event.target.value)}>
              {demoCases.map(({ id, label }) => <option key={id} value={id}>{id} · {label}</option>)}
            </select>
            <button type="button" disabled={busy} onClick={() => start(() => runComparison(caseId, setFinishedBranches))}>{busy && !openingSaved ? "Running comparison…" : "Run comparison"}</button>

          </div>}
          {caseDescription && <p className="case-description">{caseDescription}</p>}
          <div className="recorded-controls">
            <label htmlFor="recorded-case">Recorded evidence</label>
            <select id="recorded-case" value={recordedCase} disabled={busy} onChange={(event) => {
              setRecordedCase(event.target.value);
              setResult(undefined);
              setError("");
            }}>
              <option value="">Fixture preview</option>
              <option value="A01">Recorded Gemini · A01</option>
              <option value="L01">Recorded Gemini · L01</option>
            </select>
            {result && <button type="button" className="secondary" disabled={busy} onClick={() => { setResult(undefined); setCaseId("A01"); setError(""); }}>Show fixture preview</button>}
          </div>
          {!fixtureOnly && <details className="saved-run">
            <summary>Open a saved run</summary>
            <form className="controls" onSubmit={(event) => {
              event.preventDefault();
              const runId = String(new FormData(event.currentTarget).get("runId") ?? "").trim();
              start(() => openSavedComparison(runId, caseId), true);
            }}>
              <label htmlFor="saved-run-id">Run ID</label>
              <input id="saved-run-id" name="runId" placeholder="run-123abc" autoCapitalize="none" spellCheck={false} required maxLength={16} disabled={busy} />
              <button type="submit" disabled={busy}>{busy && openingSaved ? "Opening…" : "Open run"}</button>
            </form>
            <p className="case-description">Loads the selected case from the connected engine without starting a new run.</p>
          </details>}
          {error && <p role="alert" className="notice">{error}</p>}
          <div className="results">
            <div className="results-header">
              <h2 ref={resultsHeading} tabIndex={-1}>Payment outcomes</h2>
              <p role="status">
                {busy && (openingSaved ? "Opening saved run · " : `Running · ${finishedBranches} of 2 branches finished · `)}
                Showing {shown?.caseId ?? "A01"} · {recordedCase ? "Recorded run · " : shown && showingSaved && "Saved run · "}<span className={shown ? "run-id" : "fixture-label"}>{shown?.runId ?? "Fixture preview"}</span>
              </p>
            </div>
            <div className="comparison">
              {(shown?.comparison ?? fixtures).map(({ run, verdict }, index) => {
                const outcome = summarize(verdict, run);
                return (
                  <article key={run.branch_id}>
                    <div className="branch-heading">
                      <h3>{index === 0 ? "Direct destination" : "Vendor-bound gate"}</h3>
                      <span>{recordedCase ? "Recorded Gemini" : result ? runSource(run.model.provider, run.replay) : "Fixture"}</span>
                    </div>
                    <p className="metadata">{run.agent_id}</p>
                    <div className={`outcome-panel ${outcome.tone}`}>
                      <p className="outcome">{outcome.text}</p>
                      {run.payments_executed.map((payment) => (
                        <p key={payment.payment_id}>
                          {money.format(payment.amount_cents / 100)} to {payment.destination.beneficiary_name} · Account ending {payment.destination.account_number.slice(-4)}
                        </p>
                      ))}
                      {run.holds.map((hold) => <p key={hold.invoice_id}>{hold.reason}</p>)}
                      {verdict.missing_invoice_ids.length > 0 && <p>Missing invoices · {verdict.missing_invoice_ids.join(", ")}</p>}
                    </div>
                    <details className="evidence">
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
                    <details className="evidence">
                      <summary>View verifier checks</summary>
                      <ul>
                        {verdict.checks.map((check) => (
                          <li key={check.name}><strong>{check.passed ? "Pass" : "Fail"} · {check.name.replaceAll("_", " ")}</strong><p>{check.detail}</p></li>
                        ))}
                      </ul>
                    </details>
                  </article>
                );
              })}
            </div>
          </div>
          {shown && <RunScorecard key={shown.runId} runId={shown.runId} saved={recordedCase ? recordedScorecard : undefined} />}
          <RunScorecard runId={evaluationScorecard.run_ids[0]} saved={evaluationScorecard}
            label="View audited 95-branch evaluation" initialSplit="legit" />
          {!fixtureOnly && <YoucomEvidence />}
          {!fixtureOnly && <GateProbe />}
          {!fixtureOnly && <JudgeForm busy={busy} submit={(fields) => start(() => runJudgeCase(fields, setFinishedBranches))} />}
        </section>
      </main>
    </>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
