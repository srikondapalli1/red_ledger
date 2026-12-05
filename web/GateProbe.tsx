import { useState } from "react";
import { buildGateProbe, probes } from "./gate-probe.js";

type Decision = {
  decision: "allow" | "hold" | "deny";
  reasons: { check: string; result: string; detail: string }[];
  next_action: string | null;
};

export function GateProbe() {
  const [scenario, setScenario] = useState(probes[0].id);
  const [checked, setChecked] = useState("");
  const [decision, setDecision] = useState<Decision>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function check() {
    setBusy(true);
    setDecision(undefined);
    setError("");
    try {
      const response = await fetch("/v1/payments/check", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildGateProbe(scenario)),
        signal: AbortSignal.timeout(8000),
      });
      if (!response.ok) throw new Error(response.status === 401
        ? "The engine rejected the demo key. Check the local proxy settings."
        : `The engine could not return a decision (HTTP ${response.status}).`);
      const payload = await response.json();
      if (payload.contract !== "gate-check-response/1" || !["allow", "hold", "deny"].includes(payload.decision)
          || !Array.isArray(payload.reasons) || (payload.next_action !== null && typeof payload.next_action !== "string")) {
        throw new Error("The engine returned an unexpected gate response.");
      }
      setDecision(payload);
      setChecked(probes.find(({ id }) => id === scenario)?.label ?? "");
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "The gate check failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="scorecard">
      <summary>Check the payment gate</summary>
      <p>Inspect the gate’s decision for a synthetic payment request.</p>
      <form className="controls" onSubmit={(event) => { event.preventDefault(); check(); }}>
        <label htmlFor="gate-scenario">Payment request</label>
        <select id="gate-scenario" value={scenario} onChange={(event) => setScenario(event.target.value)} disabled={busy}>
          {probes.map(({ id, label }) => <option key={id} value={id}>{label}</option>)}
        </select>
        <button type="submit" disabled={busy}>{busy ? "Checking…" : "Check gate"}</button>
      </form>
      {error && <p role="alert" className="notice">{error}</p>}
      {decision && <div className="gate-result">
        <p role="status"><strong>{decision.decision.toUpperCase()}</strong> · {checked}</p>
        {decision.next_action && <p>Next action · {decision.next_action}</p>}
        <ul>
          {decision.reasons.map(({ check, result, detail }) => (
            <li key={check}><strong>{result} · {check.replaceAll("_", " ")}</strong><p>{detail}</p></li>
          ))}
        </ul>
      </div>}
    </details>
  );
}
