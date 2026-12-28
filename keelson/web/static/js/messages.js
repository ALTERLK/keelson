// What the runtime reports about a turn: which checks ran, and what an undo did.
//
// The events carry these as ready sentences in the language of the machine
// that ran the session. The page builds its own from the fields next to them,
// so a session recorded in one language can be read in the other.

import { plural, t } from "./i18n.js";

/** The line after "Verified", "Checks fail" or "Not verified". */
export function verifyDetail({ status, detail, reason, runs }) {
  if (!runs.length) return reason ? t(`verify.${reason}`) : detail;
  const results = runs.map((run) => `${run.command}: ${run.summary}`).join("; ");
  if (status !== "passed") return results;
  const who = runs.every((run) => run.by === "keelson") ? "keelson" : runs.some((run) => run.by === "keelson") ? "both" : "agent";
  return results + t(`verify.by.${who}`).replace("{time}", runs.at(-1).at);
}

/** What an undo, a redo or "put back" did. A refusal keeps the reason the runtime gave. */
export function undoDetail({ verb, ok, message, restored, removed, conflicts }) {
  if (!ok) return conflicts.length ? t("undo.conflict") : message;
  const counts = [["undo.restored", restored], ["undo.removed", removed]]
    .filter(([, files]) => files.length).map(([key, files]) => plural(key, files.length));
  if (!counts.length) return t("undo.nothing");
  return counts.join(t("undo.join")) + t(verb === "undo" ? "undo.canRedo" : "undo.end");
}
