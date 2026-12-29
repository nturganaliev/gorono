import type { AssignmentStatus } from "./assignment";
import type { Answers, Content, QuestionType, SurveySettings, Text } from "./survey";
import type { PublicSchool, Role } from "./types";

export type ResultsSummary = {
  id: string;
  survey_id: string;
  code: string;
  title: Text;
  version_number: number;
  anonymity_mode: SurveySettings["anonymity_mode"];
  status: AssignmentStatus;
  opens_at: string;
  due_at: string | null;
  recipients: number;
  started: number;
  submitted: number;
  overdue: number;
  /** Whether this administrator may see and download answers with names. */
  detailed: boolean;
  hidden: "NOT_CLOSED" | "TOO_FEW" | null;
};

export type QuestionResults = {
  id: string;
  type: QuestionType;
  text: Text;
  answered: number;
  options: { text: Text; count: number }[];
  texts: string[] | null;
};

export type Results = ResultsSummary & {
  responses: number;
  questions: QuestionResults[];
};

export type AnswerRow = {
  id: string;
  last_name: string;
  first_name: string;
  middle_name: string;
  school: PublicSchool | null;
  role: Role;
  attempt_number: number;
  submitted_at: string;
};

export type PersonAnswers = { content: Content; answers: Answers };

export const percent = (count: number, total: number) =>
  total ? Math.round((100 * count) / total) : 0;

/** "?a=1&b=2" from the values that are set. */
export function query(values: Record<string, string | null>) {
  const set = Object.entries(values).filter((entry): entry is [string, string] => !!entry[1]);
  return set.length ? `?${new URLSearchParams(set)}` : "";
}
