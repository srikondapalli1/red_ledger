/** @type {{ lastEventId: number, finished: string[], done: boolean }} */
export const initialProgress = { lastEventId: 0, finished: [], done: false };

/**
 * @param {typeof initialProgress} progress
 * @param {{ event_id: number, type: string, branch_id: string | null }} event
 * @returns {{ lastEventId: number, finished: string[], done: boolean }}
 */
export function trackRunEvent(progress, event) {
  if (progress.done || !Number.isSafeInteger(event.event_id) || event.event_id <= progress.lastEventId) {
    return progress;
  }
  const branch = event.branch_id;
  return {
    lastEventId: event.event_id,
    finished: event.type === "branch_finished" && branch && !progress.finished.includes(branch)
      ? [...progress.finished, branch]
      : progress.finished,
    done: event.type === "run_finished",
  };
}
