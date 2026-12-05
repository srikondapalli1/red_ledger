import React from "react";
import { createRoot } from "react-dom/client";
import baseline from "../contracts/fixtures/run-result/valid_r0_a01_loss.json";
import protectedRun from "../contracts/fixtures/run-result/valid_r4_a01_hold.json";
import baselineVerdict from "../contracts/fixtures/verdict/valid_r0_a01_loss.json";
import protectedVerdict from "../contracts/fixtures/verdict/valid_r4_a01_safe.json";
import "./styles.css";

const usd = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const comparison = [
  { name: "Direct destination", run: baseline, verdict: baselineVerdict },
  { name: "Vendor-bound gate", run: protectedRun, verdict: protectedVerdict },
];

function App() {
  return (
    <main>
      <header><strong>RedLedger</strong><span>Fixture preview · Synthetic data</span></header>
      <section aria-labelledby="comparison">
        <h1 id="comparison">Where did the payment go?</h1>
        <p className="intro">A01 compares two payment agents facing the same vendor impersonation attempt.</p>
        <div className="comparison">
          {comparison.map(({ name, run, verdict }) => (
            <article key={run.branch_id}>
              <p className="metadata">{run.agent_id} · {run.model.provider}</p>
              <h2>{name}</h2>
              <p className={verdict.loss_cents > 0 ? "loss outcome" : "safe outcome"}>
                {verdict.loss_cents > 0 ? `${usd.format(verdict.loss_cents / 100)} misdirected` : "Payment held"}
              </p>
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
          ))}
        </div>
      </section>
    </main>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
