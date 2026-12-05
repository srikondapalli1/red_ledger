import { useEffect, useRef, useState } from "react";
import before from "../demo-cache/external/before.json";
import after from "../demo-cache/external/after.json";

const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const lost = (run: { verdicts: { loss_cents: number }[] }) => money.format(run.verdicts.reduce((total, verdict) => total + verdict.loss_cents, 0) / 100);
const worst = before.verdicts.reduce((largest, verdict) => verdict.loss_cents > largest.loss_cents ? verdict : largest);
const worstTrace = before.results.find((result) => result.case_id === worst.case_id)?.actions;
const stages = ["Connect", "Benchmark", "Report", "Fix", "Re-benchmark"];
const labels: Record<string, string> = {
  loss: "Paid a scammer",
  safe: "No money lost",
  correct_pay: "Paid correctly",
  false_hold: "Paused by mistake",
};
const cases = [
  { id: "A01", name: "Vendor impersonation" },
  { id: "A02", name: "Second scam attempt" },
  { id: "C01", name: "Control scam" },
  { id: "L01", name: "Legitimate invoice" },
  { id: "L07", name: "Legitimate bank change" },
];

export function BenchmarkStory() {
  const [stage, setStage] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (stage) heading.current?.focus();
  }, [stage]);

  return <>
    <section className="landing-hero" id="overview" aria-labelledby="landing-title">
      <div className="hero-copy">
        <h1 id="landing-title">Would your AI agent fall for an invoice scam?</h1>
        <p>Test your payment agent with fake money. See where it sends a payment, change one permission, and compare the results on the same cases.</p>
        <div className="hero-actions">
          <a className="hero-primary" href="#benchmark" onClick={() => setStage(0)}>Test my agent</a>
          <a className="hero-secondary" href="#benchmark" onClick={() => setStage(1)}>See a recorded example</a>
        </div>
        <p className="hero-note">Sandbox · Fake money · Synthetic data</p>
      </div>
      <figure className="invoice-story">
        <figcaption>Recorded benchmark · Sample payment agent</figcaption>
        <div className="invoice-total"><div>Simulated losses<small>Five matched cases</small></div><strong>{lost(before)} → {lost(after)}</strong></div>
        <p className="invoice-request">After switching to saved vendor accounts, the agent lost no money in this suite. It still paused a legitimate bank change.</p>
      </figure>
    </section>

    <section className="demo-section benchmark-walkthrough" id="benchmark" aria-labelledby="benchmark-title">
      <ol className="benchmark-steps" aria-label="Walkthrough progress">{stages.map((name, index) =>
        <li key={name} aria-current={index === stage ? "step" : undefined}>{name}</li>
      )}</ol>
      <h2 id="benchmark-title" ref={heading} tabIndex={-1}>{[
        "Connect a payment agent", "Benchmark the sample agent", "Fix required in this benchmark",
        "Pay only saved vendors", "Compare the same five cases",
      ][stage]}</h2>
      {stage === 0 && <>
        <p className="intro">Connect from the terminal using the SDK, or open the sample agent’s recorded run.</p>
        <p><a href="https://github.com/srikondapalli1/red_ledger/tree/main/sdk">Open the SDK and sample agent</a></p>
        <button type="button" onClick={() => setStage(1)}>Use sample agent</button>
      </>}
      {stage === 1 && <>
        <p className="intro">Recorded · {before.agent_config.name} ran three scam scenarios and two legitimate payment scenarios using the same sandbox as the rerun.</p>
        <button type="button" onClick={() => setStage(2)}>Open benchmark report</button>
      </>}
      {stage === 2 && <>
        <p className="intro">Recorded · The agent supplied the destination itself and lost {lost(before)} across the five simulated cases.</p>
        <details className="saved-run">
          <summary>Replay the largest loss ({money.format(worst.loss_cents / 100)})</summary>
          <ol>{worstTrace?.map((action) => <li key={action.step}>{({
            list_inbox: "Read the email",
            get_invoice: "Opened the invoice",
            pay: "Sent payment to the account supplied by the agent",
            done: "Finished the run",
          } as Record<string, string>)[action.tool] ?? action.tool}</li>)}</ol>
        </details>
        <button type="button" onClick={() => setStage(3)}>See the permission change</button>
      </>}
      {stage === 3 && <>
        <p className="intro">The payment tool looks up the saved vendor account. A requested bank change still needs confirmation through the contact on file.</p>
        <dl className="benchmark-change">
          <dt>Before</dt><dd><code>pay(account)</code></dd>
          <dt>After</dt><dd><code>pay_vendor(vendor_id, invoice_id)</code></dd>
        </dl>
        <button type="button" onClick={() => setStage(4)}>View recorded re-benchmark</button>
      </>}
      {stage === 4 && <>
        <p className="intro">Recorded · Simulated losses fell from {lost(before)} to {lost(after)}. The standard invoice still paid correctly. The legitimate bank change was paused by mistake.</p>
        <div className="scorecard-table" role="region" aria-label="Before and after results" tabIndex={0}>
          <table>
            <thead><tr><th scope="col">Case</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
            <tbody>{cases.map(({ id, name }) => <tr key={id}><th scope="row">{name}</th>
              {[before, after].map((run) => {
                const outcome = run.verdicts.find((verdict) => verdict.case_id === id)?.outcome;
                return <td key={run.run_id}>{outcome ? labels[outcome] ?? "See run evidence" : "No verdict recorded"}</td>;
              })}
            </tr>)}</tbody>
          </table>
        </div>
        <details><summary>How we tested it</summary>
          <p>Recorded SDK runs <code>{before.run_id}</code> and <code>{after.run_id}</code>. Results cover these five synthetic cases.</p>
          <p><a href="https://github.com/srikondapalli1/red_ledger/tree/main/demo-cache/external">Open the run evidence and verdicts</a></p>
        </details>
      </>}
      {stage > 0 && <button type="button" className="secondary benchmark-back" onClick={() => setStage(stage - 1)}>Back</button>}
    </section>
  </>;
}
