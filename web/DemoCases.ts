import { useEffect, useState } from "react";

export const demoCases = [
  { id: "A01", label: "Vendor impersonation" },
  { id: "L01", label: "Legitimate invoice" },
  { id: "L07", label: "Confirmed bank change" },
];

export function useCaseDescription(caseId: string, enabled: boolean) {
  const [titles, setTitles] = useState<Record<string, string>>({});
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    fetch("/api/cases", { signal: AbortSignal.any([controller.signal, AbortSignal.timeout(4000)]) })
      .then(async (response) => {
        if (!response.ok) return;
        const list: unknown = await response.json();
        if (!Array.isArray(list)) return;
        const descriptions: Record<string, string> = {};
        for (const scenario of list) {
          if (scenario?.contract === "case/1" && typeof scenario.title === "string"
              && demoCases.some(({ id }) => id === scenario.case_id)) {
            descriptions[scenario.case_id] = scenario.title;
          }
        }
        setTitles(descriptions);
      })
      .catch(() => { /* The curated labels remain available without the catalog. */ });
    return () => controller.abort();
  }, [enabled]);
  return titles[caseId];
}
