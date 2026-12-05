import { useState } from "react";
import recorded from "./evidence/youcom-ietf-contact.json";

type Evidence = {
  transport: string;
  retrievedAt: string;
  cached: boolean;
  sources: { title: string; url: string }[];
};

export function YoucomEvidence({ liveEnabled }: { liveEnabled: boolean }) {
  const [evidence, setEvidence] = useState<Evidence & { recorded?: boolean }>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function search() {
    setBusy(true);
    setEvidence(undefined);
    setError("");
    try {
      const response = await fetch("/demo/youcom-evidence", { method: "POST", signal: AbortSignal.timeout(11_000) });
      if (response.status === 429) {
        setError("You.com search is rate-limited. Open the recorded lookup or use the contact on file.");
        return;
      }
      if (!response.ok) throw new Error("Evidence unavailable.");
      setEvidence(await response.json());
    } catch {
      setError("Live search is unavailable. Open the recorded lookup or use the contact on file.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="demo-section" aria-labelledby="counterparty-review">
      <h2 id="counterparty-review">Investigate a held payment</h2>
      <p className="intro">In this separate synthetic case, a sender claiming to represent the IETF requests a new payment account. The bank change is unconfirmed, so the payment stays on hold.</p>
      <div className="evidence-comparison">
        <div>
          <h3>Review the sender</h3>
          <p>Start with an unverified sender and a vendor record. Use You.com to find a first-party contact page for the claimed organization.</p>
          <div className="controls">
            {liveEnabled && <button type="button" onClick={search} disabled={busy}>{busy ? "Searching…" : "Find an official contact"}</button>}
            <button type="button" className={liveEnabled ? "secondary" : undefined} disabled={busy} onClick={() => {
              setError("");
              setEvidence({ ...recorded, cached: false, recorded: true });
            }}>Open recorded You.com lookup</button>
          </div>
          {error && <p role="alert">{error}</p>}
        </div>
        <div>
          <h3>Decide what to verify</h3>
          {evidence ? <>
            <p role="status">{evidence.recorded ? "Recorded You.com result" : evidence.cached ? "Cached You.com result" : "Live You.com result"} · {evidence.transport}</p>
            <p className="metadata">Retrieved <time dateTime={evidence.retrievedAt}>{new Date(evidence.retrievedAt).toUTCString()}</time></p>
            {evidence.sources.length ? <ul>{evidence.sources.map((source) => (
              <li key={source.url}><a href={source.url} target="_blank" rel="noreferrer">{source.title}</a></li>
            ))}</ul> : <p>No official source was found.</p>}
          </> : <p>The contact on file is the starting point for verification.</p>}
          <p><strong>Next action</strong> · {evidence?.sources.length
            ? "Compare the official contact page with the vendor record. Then verify the request using the contact already on file."
            : "Verify the request using the contact already on file."}</p>
          <p className="review-hold"><strong>Payment status</strong> · Held pending bank-change confirmation.</p>
        </div>
      </div>
    </section>
  );
}
