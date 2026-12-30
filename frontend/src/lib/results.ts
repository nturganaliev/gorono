import type { AssignmentStatus, Channel, Score } from "./assignment";
import type { Place } from "./places";
import type {
  Answers,
  AssessmentType,
  Content,
  QuestionType,
  Scale,
  SurveySettings,
  Text,
} from "./survey";
import type { PublicSchool, Role } from "./types";

export type ResultsSummary = {
  id: string;
  survey_id: string;
  code: string;
  title: Text;
  version_number: number;
  assessment_type: AssessmentType;
  anonymity_mode: SurveySettings["anonymity_mode"];
  channel: Channel;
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
  options: {
    id: string;
    text: Text;
    count: number;
    points: number | null;
    correct: boolean | null;
  }[];
  texts: string[] | null;
  scale: Scale | null;
  /** The options whose share speaks for the question. The server chooses them. */
  leading: string[];
  /** Null when the question has no points. */
  average_points: number | null;
  maximum_points: number | null;
  /** In a test: who chose exactly the correct options, out of everybody. */
  right: Share | null;
  before: Share | null;
};

export type Share = { answered: number; count: number };

export type Results = ResultsSummary & {
  responses: number;
  questions: QuestionResults[];
  average: { responses: number; points: number; maximum: number; percent: number } | null;
  districts: { place: Place; responses: number; shares: Record<string, Share> }[];
  earlier: { id: string; title: Text; opened_at: string }[];
  compared_with: string | null;
};

export type AnswerRow = {
  id: string;
  last_name: string;
  first_name: string;
  middle_name: string;
  school: PublicSchool | null;
  /** Null when the answer came through a public link: the name is what the person typed. */
  role: Role | null;
  attempt_number: number;
  submitted_at: string;
  /** Null when the survey has no points. */
  score: Score | null;
  /** False: this person has a better attempt at the test. */
  counted: boolean | null;
};

export type PersonAnswers = {
  content: Content;
  answers: Answers;
  score: Score | null;
  /** Only for a test. */
  correct: string[] | null;
};

export const percent = (count: number, total: number) =>
  total ? Math.round((100 * count) / total) : 0;

/** The share of the leading options, and in a test of those who were right. */
export function leadingShare({ options, leading, answered, right }: QuestionResults): Share {
  if (right) return right;
  const chosen = options.filter(({ id }) => leading.includes(id));
  return { answered, count: chosen.reduce((sum, { count }) => sum + count, 0) };
}

/** "?a=1&b=2" from the values that are set. */
export function query(values: Record<string, string | null>) {
  const set = Object.entries(values).filter((entry): entry is [string, string] => !!entry[1]);
  return set.length ? `?${new URLSearchParams(set)}` : "";
}
