import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { initialProgress, trackRunEvent } from "./run-progress.js";

const fixtures = new URL("../contracts/fixtures/run-event/", import.meta.url);
const events = readdirSync(fixtures).filter((name) => name.startsWith("valid_")).sort()
  .map((name) => JSON.parse(readFileSync(new URL(name, fixtures), "utf8")));
let progress = initialProgress;

for (const event of events) {
  const next = trackRunEvent(progress, event);
  assert.equal(next.lastEventId, event.event_id);
  assert.equal(trackRunEvent(next, event), next, "Duplicate event must be ignored");
  if (progress.lastEventId) {
    assert.equal(trackRunEvent(next, events[0]), next, "Out-of-order event must be ignored");
  }
  progress = next;
}

assert.equal(progress.done, true);
assert.deepEqual(progress.finished, ["b_r0_a01_0"]);
assert.equal(trackRunEvent(progress, { ...events[0], event_id: progress.lastEventId + 1 }), progress);
console.log("Run progress consumes ordered events and ignores stale, duplicate, and post-finish events.");
