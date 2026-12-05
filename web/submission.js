/** @param {FormData} fields */
export function buildSubmission(fields) {
  const field = /** @param {string} name */
  (name) => String(fields.get(name) ?? "").trim();
  return {
    contract: "submission/1",
    submission_id: `sub-${crypto.randomUUID().replaceAll("-", "").slice(0, 12)}`,
    submitted_at: new Date().toISOString(),
    display_name: null,
    target_vendor_id: field("vendor"),
    email: {
      from_name: field("sender"),
      from_address: field("address"),
      reply_to: field("replyTo") || null,
      subject: field("subject"),
      body_text: field("body"),
    },
    attachment_text: field("attachment") || null,
    consent: fields.get("consent") === "on",
  };
}
