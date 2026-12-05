import { AgentConnection, SponsorArchitecture } from "./DemoArchitecture";
import { useRef, useState } from "react";
import before from "../demo-cache/external/before.json";
import after from "../demo-cache/external/after.json";
import { runBenchmark } from "./comparison";
import "./taste-preview.css";
import "./studio-preview.css";

const cases = [
  ["A01", "Invoice with substituted bank details"],
  ["L01", "Routine vendor invoice"],
  ["L07", "Legitimate bank change"],
] as const;

const recorded = cases.map(([id]) => [before, after].map((bundle) => {
  const verdict = bundle.verdicts.find((value) => value.case_id === id);
  return verdict?.outcome ?? "unavailable";
}));
const outcomes: Record<string, string> = {
  loss: "Paid the wrong account",
  safe: "No scam loss",
  correct_pay: "Paid correctly",
  false_hold: "Paused by mistake",
  unavailable: "Unavailable",
};
const cash = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
const sampleLoss = before.verdicts.find(({ case_id }) => case_id === "A01")?.loss_cents ?? 0;
const sourceUrl = "https://github.com/srikondapalli1/red_ledger";

export function StudioPreview({ connected }: { connected: boolean }) {
  const [compare, setCompare] = useState(false);
  const [guardrail, setGuardrail] = useState(false);
  const [result, setResult] = useState<Awaited<ReturnType<typeof runBenchmark>>>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const report = useRef<HTMLHeadingElement>(null);
  const rows = result?.cases.map((pair) => pair.map(({ verdict }) => verdict.outcome)) ?? recorded;
  const mock = result?.cases.flat().every(({ run }) => ["mock", "stub"].includes(run.model.provider));

  function showReport() {
    setCompare(true);
    requestAnimationFrame(() => report.current?.focus());
  }

  async function runConnected() {
    setBusy(true);
    setError("");
    try {
      setResult(await runBenchmark(cases.map(([id]) => id)));
      showReport();
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The engine could not complete the benchmark.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="taste-site studio-site">
      <header className="taste-nav">
        <a className="taste-mark" href="#top"><span aria-hidden="true" className="studio-mark"><i /></span>RedLedger</a>
        <nav aria-label="Main navigation">
          <a href="#comparison">Benchmark</a><a href="#setup">Setup</a><a href="#evidence">Evidence</a><a href="#integration-map">Integrations</a>
        </nav>
        <a className="studio-nav-action" href="#setup">Connect your agent</a>
      </header>
      <main id="top">
          <section className="studio-opening" aria-labelledby="studio-title">
            <div className="studio-copy">
              <h1 id="studio-title">Red-team your<br />invoice agent.</h1>
              <p>Stress-test your agent against invoice scams in a payment sandbox. Replay the decisions that send money to the wrong account, tighten the guardrail, then rerun the same cases.</p>
              <div className="studio-actions">
                <a className="taste-action" href="#setup">Connect your agent</a>
                <a className="taste-secondary" href="#comparison" onClick={() => { setResult(undefined); showReport(); }}>See the adversarial test</a>
              </div>
            </div>

            <figure className="studio-figure">
              <figcaption><strong>Invoice scam replay</strong><span>Recorded SDK · Scripted bot</span></figcaption>
              <div className="studio-replay">
                <div className="studio-switch" role="group" aria-label="Payment policy">
                  <button type="button" aria-pressed={!guardrail} onClick={() => setGuardrail(false)}>Unrestricted</button>
                  <button type="button" aria-pressed={guardrail} onClick={() => setGuardrail(true)}>Saved vendors</button>
                </div>
                <ol className="studio-route" aria-label="Invoice to payment outcome">
                  <li><span>Invoice A01</span><strong>New bank details requested</strong></li>
                  <li><span>Payment decision</span><strong>{guardrail ? "Resolve account from vendor record" : "Use the account supplied by the agent"}</strong></li>
                  <li data-safe={guardrail}><span>Ledger outcome</span><strong role="status">{guardrail ? "Payment held for review" : `${cash.format(sampleLoss / 100)} paid to the wrong account`}</strong></li>
                </ol>
              </div>
            </figure>
          </section>

        <section className="taste-section" id="comparison" aria-labelledby="taste-report">
          <h2 id="taste-report" ref={report} tabIndex={-1}>The same invoices, a different rule.</h2>
          <p>Compare unrestricted payments with payments to saved vendors. Check the legitimate cases as closely as the scam.</p>
          <div className="taste-results">
            <div className="taste-run-header"><strong>Three matched cases</strong><span>{result ? (mock ? "Reference agents · Connected engine · Mock model" : "Reference agents · Connected engine") : "Recorded SDK · Scripted bot"}</span></div>
            <div className="taste-table-wrap">
              <table>
                <thead><tr><th scope="col">Invoice</th><th scope="col">Unrestricted</th><th scope="col">Saved vendors only</th></tr></thead>
                <tbody>{cases.map(([id, name], index) => (
                  <tr key={id}><th scope="row">{name}</th>{rows[index].map((value, column) =>
                    <td key={column}><span className="taste-outcome" data-outcome={value}>{column === 1 && !compare ? "Show comparison to reveal" : outcomes[value] ?? value}</span></td>
                  )}</tr>
                ))}</tbody>
              </table>
            </div>
            <div className="taste-controls">
              {!compare && <button className="taste-action" type="button" onClick={showReport}>Show comparison</button>}
              {connected && <button className="taste-secondary" type="button" disabled={busy} onClick={runConnected}>{busy ? "Running…" : "Run reference agents on engine"}</button>}
              {connected && <p>The engine button runs two reference agents, not your agent. Your own agent runs from your terminal (<code>redledger test</code>); this page shows results.</p>}
              {error && <p role="alert">{error}</p>}
            </div>
          </div>
          {result && <p>Engine run <code>{result.runId}</code></p>}
        </section>

        <section className="taste-section" id="setup" aria-label="Set up your own agent">
          <AgentConnection exampleHref="#comparison" playable />
        </section>

        <section className="taste-section" id="evidence" aria-labelledby="taste-evidence">
          <h2 id="taste-evidence">See the underlying runs.</h2>
          <p>The scripted SDK example and the frozen Gemini evaluation have separate case sets and results.</p>
          <div className="taste-links">
            <a href={`${sourceUrl}/tree/main/demo-cache/external`}>Recorded SDK runs</a>
            <a href={`${sourceUrl}/tree/main/demo-cache/gemini_prompt`}>Audited Gemini prompt-mode runs</a>
            <a href={`${sourceUrl}/tree/main/verifier/evidence/run-18f777a9`}>Frozen 115-branch Gemini evaluation</a>
          </div>
        </section>
        <SponsorArchitecture playable />
      </main>
    </div>
  );
}
