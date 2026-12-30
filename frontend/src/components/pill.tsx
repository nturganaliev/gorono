import type { ReactNode } from "react";

/** The colour only repeats what the words say. Anything not listed is grey. */
const TONES: Record<string, "ok" | "warn" | "bad" | "info"> = {
  ACTIVE: "ok",
  PUBLISHED: "ok",
  SUBMITTED: "ok",
  submitted: "ok",
  PENDING_APPROVAL: "warn",
  PAUSED: "warn",
  STARTED: "warn",
  started: "warn",
  paused: "warn",
  REJECTED: "bad",
  SUSPENDED: "bad",
  missed: "bad",
  STUCK: "bad",
  SLOW: "warn",
  DRAFT: "info",
  INVITED: "info",
  planned: "info",
  new: "info",
  again: "info",
};

export function Pill({ state, children }: { state: string; children: ReactNode }) {
  return (
    <span className="pill" data-tone={TONES[state]}>
      {children}
    </span>
  );
}
