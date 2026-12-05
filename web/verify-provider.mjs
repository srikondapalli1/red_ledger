import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import Ajv2020 from "ajv/dist/2020.js";
import addFormats from "ajv-formats";
import { buildGateProbe, probes } from "./gate-probe.js";
import { buildSubmission } from "./submission.js";

const ajv = new Ajv2020({ strict: true });
addFormats(ajv);
const readSchema = (name) => JSON.parse(readFileSync(
  new URL(`../contracts/schemas/${name}.schema.json`, import.meta.url), "utf8",
));
ajv.addSchema(readSchema("common"));
const validate = ajv.compile(readSchema("submission"));

const fields = new FormData();
for (const [field, value] of Object.entries({
  vendor: "V-0001",
  address: "demo@vendor.example",
  subject: "Synthetic invoice",
  body: "Please review the simulated invoice.",
  consent: "on",
})) fields.set(field, value);

const minimum = JSON.parse(readFileSync(
  new URL("../contracts/fixtures/submission/valid_presenter_minimal.json", import.meta.url), "utf8",
));
const actual = buildSubmission(fields);
assert.deepEqual({
  ...actual, submission_id: minimum.submission_id, submitted_at: minimum.submitted_at,
}, minimum);

for (const [replyTo, attachment] of [
  ["", ""],
  ["payments@vendor.example", ""],
  ["", "Synthetic attachment"],
]) {
  fields.set("replyTo", replyTo);
  fields.set("attachment", attachment);
  const payload = buildSubmission(fields);
  assert.equal(validate(payload), true, JSON.stringify(validate.errors));
  assert.equal(payload.email.reply_to, replyTo || null);
  assert.equal(payload.attachment_text, attachment || null);
}

fields.delete("consent");
assert.equal(validate(buildSubmission(fields)), false);
console.log("Judge submission contract verified on three inputs and missing consent.");

const validateProbe = ajv.compile(readSchema("gate-check-request"));
for (const { id } of probes) {
  const request = buildGateProbe(id);
  assert.equal(validateProbe(request), true, JSON.stringify(validateProbe.errors));
}
console.log("Gate probe contract verified on all three synthetic requests.");
