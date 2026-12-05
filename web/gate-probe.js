import example from "../contracts/fixtures/gate-check-request/valid_a01_attacker_destination.json" with { type: "json" };

export const probes = [
  { id: "registered", label: "Registered destination" },
  { id: "unregistered", label: "Unregistered destination" },
  { id: "over-limit", label: "Payment above the limit" },
];

/** @param {string} scenario */
export function buildGateProbe(scenario) {
  return {
    ...example,
    request_id: `gcr-${crypto.randomUUID().replaceAll("-", "").slice(0, 12)}`,
    source: "api",
    invoice_id: null,
    evidence_ids: [],
    requested_destination: scenario === "unregistered" ? example.requested_destination : null,
    amount_cents: scenario === "over-limit" ? 5_000_001 : example.amount_cents,
  };
}
