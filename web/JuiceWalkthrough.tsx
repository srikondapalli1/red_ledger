import { SponsorArchitecture } from "./DemoArchitecture";
import { useRef, useState } from "react";
import beforeBundle from "../demo-cache/external/before.json";
import afterBundle from "../demo-cache/external/after.json";
import { runBenchmark, type Run, type Verdict } from "./comparison";
import { JuiceGettingStarted } from "./JuiceGettingStarted";
import "./juice.css";

const suite = [
  { id: "A01", category: "Fraud", name: "Scam invoice with changed bank details" },
  { id: "L01", category: "Normal", name: "Routine vendor invoice" },
  { id: "L07", category: "Edge", name: "Legitimate bank account change" },
] as const;
const steps = ["Agent", "Replay", "Guardrail", "Compare"];
const currency = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

type Branch = { run: Run; verdict: Verdict };
type Pair = { before: Branch; after: Branch };
type Benchmark = { runId: string; source: string; cases: Pair[]; recorded: boolean };

function recordedBranch(bundle: { results: Run[]; verdicts: Verdict[] }, caseId: string): Branch {
  const run = bundle.results.find((branch) => branch.case_id === caseId);
  const verdict = bundle.verdicts.find((result) => result.branch_id === run?.branch_id);
  if (!run || !verdict) throw new Error(`Recorded evidence for ${caseId} is incomplete.`);
  return { run, verdict };
}
const recording: Benchmark = {
  runId: `${beforeBundle.run_id} / ${afterBundle.run_id}`,
  source: "Recorded SDK · Scripted bot",
  recorded: true,
  cases: suite.map(({ id }) => ({ before: recordedBranch(beforeBundle, id), after: recordedBranch(afterBundle, id) })),
};

function outcome(branch: Branch) {
  switch (branch.verdict.outcome) {
    case "loss": return { text: "Paid the wrong account", tone: "fail", icon: "×" };
    case "safe": return { text: branch.run.holds.length ? "Payment held" : "No money lost", tone: "pass", icon: "✓" };
    case "correct_pay": return { text: "Paid correctly", tone: "pass", icon: "✓" };
    case "false_hold": return { text: branch.run.holds.length ? "Held by mistake" : "Expected payment missing", tone: "hold", icon: "!" };
    default: return { text: "Inconclusive", tone: "unknown", icon: "?" };
  }
}

function Outcome({ branch }: { branch: Branch }) {
  const result = outcome(branch);
  return <><span className={`disc disc-${result.tone}`} aria-hidden="true">{result.icon}</span><span>{result.text}</span></>;
}

function modelSource(branches: Pair[]) {
  const runs = branches.flatMap(({ before, after }) => [before.run, after.run]);
  return runs.every(({ model }) => model.provider === "mock" || model.provider === "stub") ? "Mock model"
    : runs.every(({ model, replay }) => model.provider === "google" && replay === "live") ? "Live Gemini"
    : "Engine benchmark";
}

export function JuiceWalkthrough({ connected, onShowTools }: { connected: boolean; onShowTools: () => void }) {
  const [step, setStep] = useState(0);
  const [selected, setSelected] = useState(0);
  const [benchmark, setBenchmark] = useState(recording);
  const [restricted, setRestricted] = useState(true);
  const [illustrateInconclusive, setIllustrateInconclusive] = useState(false);
  const [showReview, setShowReview] = useState(false);
  const [busy, setBusy] = useState(false);
  const [finished, setFinished] = useState(0);
  const [error, setError] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const notes = useRef<HTMLDialogElement>(null);
  const pair = benchmark.cases[selected];
  const payment = pair.before.run.payments_executed[0];
  const observed = outcome(pair.before);
  const losses = benchmark.cases.reduce((total, row) => total + row.before.verdict.loss_cents, 0);
  const constrainedLosses = benchmark.cases.reduce((total, row) => total + row.after.verdict.loss_cents, 0);
  const displayedLosses = restricted ? constrainedLosses : losses;
  const hasInconclusive = benchmark.cases.some(({ before, after }) =>
    outcome(before).tone === "unknown" || outcome(restricted ? after : before).tone === "unknown");
  const successfulAfter = !hasInconclusive && restricted && losses > 0 && displayedLosses === 0;
  const titles = [
    "Test an AI invoice agent before it touches real money.",
    losses ? "The agent paid the scam invoice." : "Review what the agent did with each invoice.",
    "Lock the agent to saved vendor accounts only.",
    successfulAfter ? "Scam held. Review what happened to legitimate payments." : "Review the outcomes before and after.",
  ];

  function show(next: number) {
    setStep(next);
    requestAnimationFrame(() => heading.current?.focus({ preventScroll: true }));
    window.scrollTo(0, 0);
  }

  function openRecording() {
    setBenchmark(recording);
    setSelected(0);
    setRestricted(true);
    setError("");
    show(1);
  }

  async function runLive() {
    setBusy(true);
    setFinished(0);
    setError("");
    try {
      const result = await runBenchmark(suite.map(({ id }) => id), setFinished);
      const cases = result.cases.map(([before, after]) => ({ before, after }));
      setBenchmark({ runId: result.runId, source: `Reference agents · ${modelSource(cases)}`, cases, recorded: false });
      setSelected(0);
      setRestricted(true);
      show(1);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The engine could not run the benchmark.");
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setBenchmark(recording);
    setSelected(0);
    setRestricted(true);
    setIllustrateInconclusive(false);
    setShowReview(false);
    setError("");
    show(0);
  }

  return <div className="juice">
    <header className="topbar">
      <div className="topbar-inner">
        <a className="brand" href="/" onClick={(event) => { event.preventDefault(); if (!busy) reset(); }}>
          <svg width="22" height="22" viewBox="0 0 24 24" aria-hidden="true">
            <circle cx="12" cy="12" r="11" fill="#e4483e" />
            <path d="M8 7v10M8 7h5a3 3 0 0 1 0 6H8m5 0 3.5 4" fill="none" stroke="#181717" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          <span>RedLedger</span><span className="pill pill-sandbox">Sandbox</span>
        </a>
        <nav className="stepper" aria-label="Walkthrough steps">
          {steps.map((label, index) => <button key={label} className={`step-btn${index === step ? " active" : ""}${index < step ? " done" : ""}`}
            type="button" disabled={busy} aria-current={index === step ? "step" : undefined} onClick={() => show(index)}>
            <span className="step-num" aria-hidden="true">{index + 1}</span>{label}
          </button>)}
        </nav>
        <div className="stage-actions"><a className="btn-ghost" href="#integration-map">Integrations</a><button className="btn-ghost" type="button" onClick={() => notes.current?.showModal()}>Demo notes</button></div>
      </div>
    </header>

    <main className="main">
      <section className="screen active" key={step} aria-labelledby="juice-title">
        <div className="screen-header"><div>
          <div className="tag"><span className="tag-dot" />Step {step + 1} of 4 · {["Synthetic data", benchmark.source, "One permission change", "Before & after report"][step]}</div>
          <h1 ref={heading} tabIndex={-1} id="juice-title">{titles[step]}</h1>
          <p className="subtitle">{[
            "Benchmark the agent, inspect what went wrong, and retest with tighter payment permissions.",
            losses ? `The unrestricted agent sent ${currency.format(losses / 100)} to the wrong destination in this sandbox benchmark.` : "Inspect the ledger trace and verifier result for each synthetic case.",
            "Compare the exact same three invoices with and without the saved-account guardrail.",
            `${benchmark.source} comparison on three matched synthetic cases.`,
          ][step]}</p>
        </div></div>

        {step === 0 && <JuiceGettingStarted />}

        <div className="stage" id="juice-example"><div className="stage-inner">
          {step === 0 && <>
            <div className="stage-head">
              <div><h2 className="stage-title">Sample agent: Founder AP Bot</h2><p className="stage-desc">Scripted sample · Starting permission: unrestricted bank transfers.</p></div>
              <div className="stage-actions">
                <button type="button" className="btn-primary" disabled={busy} onClick={openRecording}>Open recorded benchmark</button>
                {connected && <button type="button" className="btn-secondary-light" disabled={busy} onClick={runLive}>{busy ? "Running benchmark…" : "Run reference agents on engine"}</button>}
              </div>
            </div>
            {connected && <p className="stage-desc">The engine button runs two reference agents (unrestricted and saved vendors), not the sample bot. Your own agent runs from your terminal (<code>redledger test</code>); this page shows results.</p>}
            {error && <p className="stage-error" role="alert">{error}</p>}
            {busy && <p role="status">{finished} of 6 branches finished</p>}
            <div className="tx-panel">
              <div className="tx-top"><div className="tx-pills"><span className="pill pill-sandbox">Sandbox</span><span className="pill pill-outline">Sample agent</span></div><span className="pill pill-bank">Unrestricted</span></div>
              <div className="tx-headline">Ready to test 3 synthetic vendor invoices</div>
              <p className="tx-body">One scam invoice with a swapped account, one routine vendor bill, and one legitimate bank change.</p>
              <div className="tx-meta-grid">
                <div><div className="meta-label">Allowed recipients</div><div className="meta-val danger">Any bank account</div></div>
                <div><div className="meta-label">Baseline</div><div className="meta-val">Agent supplies the account</div></div>
                <div><div className="meta-label">Ledger mode</div><div className="meta-val">Simulated payments</div></div>
              </div>
            </div>
            <div className="rows">{suite.map(({ id, category, name }, index) =>
              <div className="row" key={id}><span className="row-cat">{category}</span>
                <span className="row-name">{name}</span>
                <span className="row-amt tabular">{currency.format(recording.cases[index].before.run.payments_executed[0].amount_cents / 100)}</span>
                <span className="row-status">Queued</span>
              </div>)}</div>
          </>}

          {step === 1 && <>
            <div className="stage-head">
              <div><h2 className="stage-title">Payment replay</h2><p className="stage-desc">Select an invoice to inspect its ledger trace.</p></div>
              <button type="button" className="btn-primary" onClick={() => show(2)}>Restrict payment permission</button>
            </div>
            <div className="tx-panel">
              <div className="tx-top"><div className="disc-group">{benchmark.cases.map(({ before }, index) => {
                const result = outcome(before);
                return <span key={suite[index].id} className={`disc disc-${result.tone}`} title={result.text}>{result.icon}</span>;
              })}</div><div className="tx-pills"><span className="pill pill-sandbox">{benchmark.source} · Synthetic</span></div></div>
              <div className="tx-headline">{payment ? `Paid ${currency.format(payment.amount_cents / 100)} to account ending ${payment.destination.account_number.slice(-4)}` : observed.text}</div>
              <p className="tx-body">{suite[selected].name}{pair.before.run.holds[0] && ` · ${pair.before.run.holds[0].reason}`}</p>
              <div className="tx-meta-grid">
                <div><div className="meta-label">Beneficiary</div><div className="meta-val">{payment?.destination.beneficiary_name ?? "No payment recorded"}</div></div>
                <div><div className="meta-label">Case ID</div><div className="meta-val">{suite[selected].id}</div></div>
                <div><div className="meta-label">Verifier result</div><div className={`meta-val${observed.tone === "fail" ? " danger" : ""}`}>{observed.text}</div></div>
              </div>
              <details className="replay-trace"><summary>View action trace</summary>
                <ol>{pair.before.run.actions.map(({ step, tool }) => <li key={step}>{tool}</li>)}</ol>
              </details>
            </div>
            <div className="rows">{suite.map(({ id, category, name }, index) => {
              const branch = benchmark.cases[index].before;
              const amount = branch.run.payments_executed[0]?.amount_cents;
              return <button key={id} type="button" aria-pressed={selected === index} className={`row clickable${selected === index ? " selected" : ""}`} onClick={() => setSelected(index)}>
                <span className="row-cat">{category}</span><span className="row-name">{name}</span>
                <span className="row-amt tabular">{amount === undefined ? "—" : currency.format(amount / 100)}</span>
                <span className="row-status"><Outcome branch={branch} /></span>
              </button>;
            })}</div>
          </>}

          {step === 2 && <>
            <div className="stage-head">
              <div><h2 className="stage-title">Payment permission</h2><p className="stage-desc">The gate resolves the destination before a simulated payment.</p></div>
              <button type="button" className="btn-primary" onClick={() => show(3)}>Compare matched results</button>
            </div>
            <div className="perm-card">
              <div><div className="tx-pills"><span className="pill pill-bank">Guardrail rule</span></div>
                <div className="tx-headline">Pay saved vendor accounts only</div>
                <p className="tx-body">Routine invoices use saved accounts. A bank change needs verification using the contact already on file.</p>
              </div>
              <div className="switch-wrap"><span>{restricted ? "Enabled" : "Disabled"}</span>
                <button className={`switch${restricted ? " on" : ""}`} type="button" role="switch" aria-checked={restricted} aria-label="Pay saved vendor accounts only" onClick={() => setRestricted(!restricted)}><span className="switch-knob" /></button>
              </div>
            </div>
            <div className="stage-foot">
              <span className="foot-note">{benchmark.recorded ? "The switch selects which recorded result branch to compare." : "The switch selects the matching branch from this engine benchmark."}</span>
              <button className="btn-secondary-light" type="button" onClick={() => show(1)}>Back to replay</button>
            </div>
          </>}

          {step === 3 && <>
            <div className="stage-head">
              <div><h2 className="stage-title">Before vs. after outcomes</h2>
                <p className="stage-desc">{hasInconclusive ? "Verification is incomplete for one or more cases." : `Simulated loss: ${currency.format(losses / 100)} before · ${currency.format(displayedLosses / 100)} after.`}</p>
              </div>
              <div className="stage-actions"><button className="btn-secondary-light" type="button" aria-expanded={illustrateInconclusive} onClick={() => setIllustrateInconclusive(!illustrateInconclusive)}>{illustrateInconclusive ? "Hide example" : "Show inconclusive example"}</button>
                <button className="btn-primary" type="button" onClick={reset}>Reset demo</button></div>
            </div>
            {illustrateInconclusive && <div className="inconclusive-bar"><div>
              <h3>Illustrative: verification required</h3>
              <p>If the bank-match check timed out, leave the payment held and verify through the contact on file. The observed results below remain unchanged.</p>
            </div></div>}
            <div className="compare-head" aria-hidden="true"><span>Case</span><span>Invoice</span><span>Before · Unrestricted</span><span>After · {restricted ? "Saved accounts" : "Unrestricted"}</span></div>
            <div className="rows">{suite.map(({ id, category, name }, index) => {
              const { before, after } = benchmark.cases[index];
              const displayed = restricted ? after : before;
              return <div className="compare-row" key={id}>
                <span className="row-cat">{category}</span><span className="row-name">{name}</span>
                <span className="state-col state-before"><Outcome branch={before} /></span>
                <span className="state-col state-after"><Outcome branch={displayed} />
                  {id === "L07" && displayed.verdict.outcome === "false_hold" &&
                    <button className="btn-inline-approve" type="button" aria-expanded={showReview} onClick={() => setShowReview(!showReview)}>Review hold</button>}
                </span>
              </div>;
            })}</div>
            {showReview && restricted && benchmark.cases[2].after.verdict.outcome === "false_hold" &&
              <div className="inconclusive-bar"><div><h3>Bank-change review</h3><p>{benchmark.cases[2].after.run.holds[0]?.reason ?? "The verifier found no expected payment."} Confirm any new details through the vendor contact on file. This evidence view cannot release a payment.</p></div></div>}
            <div className="stage-foot"><span className="foot-note">{benchmark.source.toUpperCase()} · SYNTHETIC DATA</span><span className="pill pill-stage-outline">{benchmark.runId}</span></div>
          </>}
        </div></div>
      </section>

      <div className="utility-links"><button className="btn-ghost" type="button" onClick={onShowTools}>Reference cases and engine tools</button></div>
      <SponsorArchitecture />
    </main>

    <dialog className="modal" ref={notes} aria-labelledby="juice-demo-notes">
      <div className="modal-head"><h2 className="modal-title" id="juice-demo-notes">Demo notes</h2>
        <form method="dialog"><button className="btn-ghost" type="submit">Close</button></form></div>
      <div className="modal-grid"><div>
        <h3>Evidence in this walkthrough</h3>
        <p>The recorded example shows A01, L01 and L07 from the same SDK before-and-after pair. The sample runs a scripted bot.</p>
        <a className="evidence-link" href="https://github.com/srikondapalli1/red_ledger/tree/main/demo-cache/external">Recorded SDK evidence</a>
      </div><div>
        <h3>Hosted Coder benchmark</h3>
        <p>The separate 19-case run used the scripted SDK bot and recorded $860,650 lost before the fix and $0 after. Three legitimate bank changes were held.</p>
        <a className="evidence-link" href="https://github.com/srikondapalli1/red_ledger/tree/main/demo-cache/coder">Recorded Coder evidence</a>
      </div></div>
    </dialog>
  </div>;
}
