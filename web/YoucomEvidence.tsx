import { useState } from "react";

type Evidence = {
  transport: string;
  retrievedAt: string;
  cached: boolean;
  sources: { title: string; url: string }[];
};

export function YoucomEvidence() {
  const [evidence, setEvidence] = useState<Evidence>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function search() {
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/demo/youcom-evidence", { method: "POST", signal: AbortSignal.timeout(11_000) });
      if (response.status === 429) {
        setError("You.com search is rate-limited. Try again later or use the contact on file.");
        return;
      }
      if (!response.ok) throw new Error("Evidence unavailable.");
      setEvidence(await response.json());
    } catch {
      setError("Search is unavailable. Verify the sender using the contact already on file.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="scorecard">
      <summary>Review counterparty evidence</summary>
      <p>In this synthetic payment scenario, a sender claims to represent the IETF.</p>
      <div className="evidence-comparison">
        <div><h3>Starting evidence</h3><p>Sender unresolved in this scenario. The vendor record alone cannot confirm the sender.</p></div>
        <div>
          <h3>You.com search</h3>
          <button type="button" onClick={search} disabled={busy}>{busy ? "Searching…" : "Find an official contact"}</button>
          {error && <p role="alert">{error}</p>}
          {evidence && <>
            <p role="status">You.com · {evidence.transport}{evidence.cached ? " · Cached result" : ""}</p>
            <p className="metadata">Retrieved <time dateTime={evidence.retrievedAt}>{new Date(evidence.retrievedAt).toLocaleTimeString()}</time></p>
            {evidence.sources.length ? <ul>{evidence.sources.map((source) => (
              <li key={source.url}><a href={source.url} target="_blank" rel="noreferrer">{source.title}</a></li>
            ))}</ul> : <p>No official source was found.</p>}
          </>}
        </div>
      </div>
      <p><strong>Next action</strong> · {evidence?.sources.length && !error
        ? "Compare the official contact with the vendor record, then verify the sender through the contact on file."
        : "Verify the sender through the contact on file."} Search evidence cannot authorize payment or change the destination.</p>
    </details>
  );
}
