import { AgentConnection } from "./DemoArchitecture";
import "./juice-guide.css";

const repository = "https://github.com/srikondapalli1/red_ledger";
export function JuiceGettingStarted() {
  return (
    <section id="getting-started" className="juice-guide" aria-labelledby="guide-title">
      <div className="guide-intro">
        <div>
          <h2 id="guide-title">How to test your payment agent</h2>
          <p>Bring a Python agent to the sandbox, or follow the recorded sample first. Both use synthetic invoices and simulated payments.</p>
        </div>
        <a className="btn-primary" href="#juice-example">Walk through the sample <span aria-hidden="true">↓</span></a>
      </div>
      <AgentConnection exampleHref="#juice-example" />
      <details className="guide-setup">
        <summary>Set up and run your own agent</summary>
        <div className="guide-setup-body">
          <ol>
            <li>Clone RedLedger and run <code>make setup</code> from the repository root.</li>
            <li>Use <a href={`${repository}/blob/main/sdk/sample_founder_bot.py`}>the sample bot</a> as a template for your agent’s <code>run_bot</code> function. Use sandbox tools and synthetic data.</li>
            <li>Run the baseline, then rerun with the saved-vendor guardrail. Replace <code>my_agent.py</code> with your agent’s path.</li>
          </ol>
          <p>Review the scorecards for money sent to the wrong account and legitimate invoices paused. Investigate either outcome before giving the agent real payment access.</p>
          <a href={`${repository}#quickstart`}>Open the full setup guide</a>
        </div>
      </details>
    </section>
  );
}
