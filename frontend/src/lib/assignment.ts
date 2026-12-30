import type messages from "../../messages/ru.json";
import type { Answers, Content, SurveySettings, Text } from "./survey";
import type { Role } from "./types";

export type AssignmentStatus = keyof typeof messages.AssignmentStatus;

/** Chosen people who sign in, or whoever has the link. */
export type Channel = "ACCOUNTS" | "PUBLIC";

export type Assignment = {
  id: string;
  version_number: number;
  status: AssignmentStatus;
  opens_at: string;
  due_at: string | null;
  /** By the clock of the server. */
  started: boolean;
  ended: boolean;
  max_attempts: number | null;
  channel: Channel;
  /** The address of a public link. */
  public_url: string | null;
  response_limit: number | null;
  targets: { school_id: string | null; role: Role | null; user_id: string | null }[];
  recipients: number;
  submitted: number;
};

export type MyAssignment = {
  id: string;
  title: Text;
  anonymity_mode: SurveySettings["anonymity_mode"];
  status: AssignmentStatus;
  due_at: string | null;
  attempts_used: number;
  progress: "ASSIGNED" | "STARTED" | "SUBMITTED";
  can_answer: boolean;
};

export type MyAssignmentDetail = MyAssignment & {
  content: Content;
  draft: Answers;
  /** Until the end; below zero after it, null without an end. */
  seconds_left: number | null;
  /** How long after the end a started answer is still accepted. */
  grace_seconds: number;
  responses: { attempt_number: number; submitted_at: string }[];
};

export type AnswerProblem = { question_id: string; code: "required" | "invalid" };

export function stateOf(item: MyAssignment): Exclude<keyof typeof messages.My, "title"> {
  if (item.can_answer) {
    return ({ ASSIGNED: "new", STARTED: "started", SUBMITTED: "again" } as const)[item.progress];
  }
  if (item.attempts_used) return "submitted";
  return item.status === "PAUSED" ? "paused" : "missed";
}
