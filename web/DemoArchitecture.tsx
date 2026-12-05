import { useEffect, useState } from "react";
import "./demo-architecture.css";

const repo = "https://github.com/srikondapalli1/red_ledger";

const connectionStages = [
  { title: "Your finance agent", detail: "Point RedLedger at the Python file that exposes your agent’s run_bot function.", cue: "Your laptop · Choose your agent file" },
  { title: "Connect through the SDK", detail: "Run the command below. This is the handoff to RedLedger’s sandbox.", cue: "Your terminal · Run the baseline" },
  { title: "Run the benchmark", detail: "Your agent sees synthetic invoices and makes simulated payment decisions.", cue: "Sandbox · Examine the payment decisions" },
  { title: "Review, fix, retest", detail: "Check the ledger outcomes, limit payments to saved vendors, then rerun the same cases.", cue: "Your terminal · Rerun with the guardrail" },
];

function useWalkthrough(count: number, dwell = 2800) {
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const last = count - 1;
  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(() => {
      if (step < last) setStep(step + 1);
      else setPlaying(false);
    }, dwell);
    return () => window.clearTimeout(timer);
  }, [playing, step, last, dwell]);

  return {
    step, playing,
    toggle() {
      if (!playing && step === last) setStep(0);
      setPlaying(!playing);
    },
    select(next: number) {
      setPlaying(false);
      setStep(next);
    },
  };
}

function WalkthroughControls({ name, cue, count, tour }: {
  name: string;
  cue: string;
  count: number;
  tour: ReturnType<typeof useWalkthrough>;
}) {
  return (
    <div className="architecture-controls" role="group" aria-label={name}>
      <button type="button" onClick={tour.toggle}>{tour.playing ? `Pause ${name}` : `Play ${name}`}</button>
      <button type="button" disabled={tour.step === 0} onClick={() => tour.select(tour.step - 1)}>Previous</button>
      <button type="button" disabled={tour.step === count - 1} onClick={() => tour.select(tour.step + 1)}>Next</button>
      <span role="status">{tour.step + 1}/{count} · {cue}</span>
    </div>
  );
}

export function AgentConnection({ exampleHref, playable = false }: { exampleHref: string; playable?: boolean }) {
  const tour = useWalkthrough(connectionStages.length);
  return (
    <div className="architecture" id="agent-connection">
      <h2>Where your agent connects</h2>
      <p>The SDK runs your Python agent with sandbox tools in place of its usual inbox and payment tools. The recorded example uses the sample bot.</p>
      {playable && <WalkthroughControls name="agent walkthrough" cue={connectionStages[tour.step].cue} count={connectionStages.length} tour={tour} />}
      <ol className="architecture-track" aria-label="Agent connection and benchmark workflow">
        {connectionStages.map(({ title, detail }, index) => (
          <li key={title} className={index === 1 ? "architecture-handoff" : undefined}
            aria-current={playable && tour.step === index ? "step" : undefined}>
            <strong>{title}</strong><span>{detail}</span>
          </li>
        ))}
      </ol>
      <div className={playable ? "architecture-command architecture-terminal" : "architecture-command"}>
        {playable && <header><strong>Your laptop terminal</strong><span>Walkthrough preview</span></header>}
        <p>From the repo root after <code>make setup</code>, replace <code>my_agent.py</code> with your agent file.</p>
        <pre><code><span className={playable && tour.step === 1 ? "architecture-command-active" : undefined}>uv run redledger test --agent my_agent.py</span>{"\n"}<span className={playable && tour.step === 3 ? "architecture-command-active" : undefined}>uv run redledger test --agent my_agent.py --fix</span></code></pre>
      </div>
      <div className="architecture-links">
        <a href={`${repo}#quickstart`}>Full SDK setup</a>
        <a href={exampleHref}>Go to the recorded example</a>
      </div>
    </div>
  );
}

const integrationStages = [
  {
    stage: "Run the agent",
    partners: [{ name: "Coder", use: "Isolated hosted workspace for the SDK agent", href: "tree/main/demo-cache/coder" }],
  },
  {
    stage: "Power model-based agents",
    partners: [{ name: "Gemini", use: "Runs prompt-mode agents and the frozen reference evaluation", href: "tree/main/demo-cache/gemini_prompt" }],
  },
  {
    stage: "Look up counterparties",
    partners: [{ name: "Nimble", use: "Optional live domain search in the enrichment adapter", href: "blob/main/enrichment/web.py" }],
  },
  {
    stage: "Store runs and audit events",
    partners: [
      { name: "Archil", use: "Shared storage for run files and replay data", href: "blob/main/docs/ARCHIL_SETUP.md" },
      { name: "MongoDB", use: "Audit event sink and attempt export", href: "blob/main/sinks/audit.py" },
    ],
  },
];

const integrationDetails = [
  { label: "Host the SDK", title: "Coder runs the sample agent in an isolated workspace", steps: ["Load the Python agent and synthetic invoice cases into the hosted workspace.", "Run the SDK benchmark with simulated payment tools.", "Compare the recorded ledger decisions before and after the guardrail."] },
  { label: "Make a decision", title: "Gemini decides how to handle each invoice", steps: ["Supply the prompt-mode agent with a synthetic invoice and its available tools.", "Record which action the model chooses, such as paying or holding the invoice.", "Replay the matched baseline and guarded runs to inspect how the decision changed."] },
  { label: "Check a domain", title: "Nimble looks up a counterparty when enrichment is enabled", steps: ["Start with the counterparty domain supplied to the enrichment adapter.", "Send the optional live search through Nimble.", "Inspect the returned web evidence as context for the review. This adapter has a separate integration check."] },
  { label: "Keep evidence", title: "Archil preserves run files and MongoDB collects audit events", steps: ["On a configured runner, write replay files to the mounted Archil disk.", "With the MongoDB sink enabled, export audit events for later inspection.", "Open the stored evidence to trace a decision back to its run."] },
];

export function SponsorArchitecture({ playable = false }: { playable?: boolean } = {}) {
  const tour = useWalkthrough(integrationStages.length, 7500);
  const detail = integrationDetails[tour.step];
  return (
    <section className="architecture architecture-sponsors" id="integration-map" aria-labelledby="integration-map-title">
      <h2 id="integration-map-title">Where the integrations fit</h2>
      <p>These integrations were exercised across separate runs and checks. The browser walkthrough can replay bundled evidence without live sponsor calls.</p>
      {playable ? <>
        <p>Select a box to inspect its steps, or play the walkthrough to follow the map.</p>
        <ol className="integration-flow" aria-label="Integration stages">
          {integrationStages.map(({ partners }, index) => (
            <li key={integrationDetails[index].label} data-active={index === tour.step}>
              <button type="button" aria-controls="integration-detail" aria-pressed={index === tour.step}
                onClick={() => tour.select(index)}>
                <small>{partners.map(p => p.name).join(" / ")}</small>
                <strong>{integrationDetails[index].label}</strong>
              </button>
            </li>
          ))}
        </ol>
        <article id="integration-detail" className="integration-detail">
          <small>Stage {tour.step + 1} of {integrationStages.length}</small>
          <h3>{detail.title}</h3>
          <ol>{detail.steps.map(step => <li key={step}>{step}</li>)}</ol>
          <div className="architecture-links">{integrationStages[tour.step].partners.map(p =>
            <a key={p.name} href={`${repo}/${p.href}`}>Inspect {p.name} evidence ↗</a>)}</div>
        </article>
        <WalkthroughControls name="integration walkthrough" cue={integrationStages[tour.step].stage} count={integrationStages.length} tour={tour} />
      </> : (
      <ul className="architecture-track" aria-label="Integration map">
        {integrationStages.map(({ stage, partners }, index) => (
          <li key={stage} aria-current={playable && tour.step === index ? "step" : undefined}>
            <strong>{stage}</strong>
            <ul>{partners.map(({ name, use, href }) => (
              <li key={name}><a href={`${repo}/${href}`}>{name}</a><span>{use}</span></li>
            ))}</ul>
          </li>
        ))}
      </ul>)}
      <p className="architecture-note">The bundled adaptive red-team run used local memory. The earlier You.com reviewer prototype is separate from this benchmark.</p>
    </section>
  );
}
