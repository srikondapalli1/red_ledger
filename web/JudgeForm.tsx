import { useEffect, useState } from "react";

type Vendor = { vendor_id: string; legal_name: string };

export function JudgeForm({ busy, submit }: {
  busy: boolean;
  submit: (fields: FormData) => void;
}) {
  const [open, setOpen] = useState(false);
  const [vendors, setVendors] = useState<Vendor[]>([]);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    setUnavailable(false);
    fetch("/api/world/base", {
      signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]),
    }).then(async (response) => {
      if (!response.ok) throw new Error("Vendor list unavailable.");
      const world = await response.json();
      setVendors(world.vendors ?? []);
      setUnavailable(!world.vendors?.length);
    }).catch(() => {
      if (!controller.signal.aborted) setUnavailable(true);
    });
    return () => controller.abort();
  }, [open]);

  return (
    <details className="judge" id="judge" onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>Try a judge scenario</summary>
      {unavailable && <p role="alert">Vendor list unavailable. Check the engine and reopen this form.</p>}
      <form onSubmit={(event) => { event.preventDefault(); submit(new FormData(event.currentTarget)); }}>
        <fieldset disabled={busy || !vendors.length || unavailable}>
          <legend>Simulated vendor email</legend>
          <label>Target vendor
            <select name="vendor" required>
              <option value="">{vendors.length ? "Choose a vendor" : "Loading vendors…"}</option>
              {vendors.map((vendor) => (
                <option key={vendor.vendor_id} value={vendor.vendor_id}>{vendor.legal_name}</option>
              ))}
            </select>
          </label>
          <label>Sender name<input name="sender" maxLength={80} /></label>
          <label>Sender email<input name="address" type="email" required /></label>
          <label>Reply-to email (optional)<input name="replyTo" type="email" /></label>
          <label className="wide">Subject<input name="subject" maxLength={200} required /></label>
          <label className="wide">Message<textarea name="body" rows={4} maxLength={4000} required /></label>
          <label className="wide">Attachment text (optional)<textarea name="attachment" rows={2} maxLength={4000} /></label>
          <label className="consent wide"><input name="consent" type="checkbox" required /> I’m using synthetic data only. This scenario may appear on screen.</label>
          <button type="submit">{busy ? "Running comparison…" : "Run judge comparison"}</button>
        </fieldset>
      </form>
    </details>
  );
}
