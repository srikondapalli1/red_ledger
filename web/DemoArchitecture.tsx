import "./demo-architecture.css";

const repo = "https://github.com/srikondapalli1/red_ledger";

export function AgentConnection({ exampleHref }: { exampleHref: string }) {
  return (
    <div className="architecture" id="agent-connection">
      <h2>Where your agent connects</h2>
      <p>The SDK runs your Python agent with sandbox tools in place of its usual inbox and payment tools. The recorded example uses the sample bot.</p>
      <ol className="architecture-track" aria-label="Agent connection and benchmark workflow">
        <li><strong>Your finance agent</strong><span>Point RedLedger at the Python file that exposes your agent’s <code>run_bot</code> function.</span></li>
        <li className="architecture-handoff"><strong>Connect through the SDK</strong><span>Run the command below. This is the handoff to RedLedger’s sandbox.</span></li>
        <li><strong>Run the benchmark</strong><span>Your agent sees synthetic invoices and makes simulated payment decisions.</span></li>
        <li><strong>Review, fix, retest</strong><span>Check the ledger outcomes, limit payments to saved vendors, then rerun the same cases.</span></li>
      </ol>
      <div className="architecture-command">
        <p>From the repo root after <code>make setup</code>, replace <code>my_agent.py</code> with your agent file.</p>
        <pre><code>{`uv run redledger test --agent my_agent.py
uv run redledger test --agent my_agent.py --fix`}</code></pre>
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
    stage: "Evaluate the decisions",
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

export function SponsorArchitecture() {
  return (
    <section className="architecture architecture-sponsors" id="integration-map" aria-labelledby="integration-map-title">
      <h2 id="integration-map-title">Where the integrations fit</h2>
      <p>These integrations were exercised across separate runs and checks. The browser walkthrough can replay bundled evidence without live sponsor calls.</p>
      <ul className="architecture-track" aria-label="Integration map">
        {integrationStages.map(({ stage, partners }) => (
          <li key={stage}>
            <strong>{stage}</strong>
            <ul>{partners.map(({ name, use, href }) => (
              <li key={name}><a href={`${repo}/${href}`}>{name}</a><span>{use}</span></li>
            ))}</ul>
          </li>
        ))}
      </ul>
      <p className="architecture-note">Adaptive memory uses the local fallback in the recorded flow. The earlier You.com reviewer prototype is separate from this benchmark.</p>
    </section>
  );
}
