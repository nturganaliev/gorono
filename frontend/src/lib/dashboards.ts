import type { AssignmentStatus } from "./assignment";
import type { Place } from "./places";
import type { Text } from "./survey";
import type { PublicSchool, Role } from "./types";

type Counts = { recipients: number; submitted: number };

export type SurveyChoice = {
  id: string;
  survey_id: string;
  title: Text;
  status: AssignmentStatus;
  opens_at: string;
  due_at: string | null;
};

/** Everyone who has answered by the end of the day. */
export type DayTotal = { day: string; total: number };

export type Attention = {
  kind: "SILENT_SCHOOLS" | "NO_DIRECTOR" | "WAITING" | "NOT_ENTERED";
  urgent: boolean;
  count: number;
  schools: PublicSchool[];
};

export type Today = Counts & {
  surveys: SurveyChoice[];
  survey: SurveyChoice | null;
  days_running: number;
  days_left: number | null;
  /** Empty for an anonymous survey: the time of its answers is not kept. */
  days: DayTotal[];
  today: number | null;
  yesterday: number | null;
  forecast: number | null;
  waiting: number;
  waiting_days: number | null;
  attention: Attention[];
};

export type Area = Counts & {
  place: Place | null;
  roles: (Counts & { role: Role })[];
};

export type AreaSchool = Counts & {
  school: PublicSchool;
  area_id: string | null;
  week: number | null;
  pace: "STUCK" | "SLOW" | null;
};

export type Areas = Counts & {
  surveys: SurveyChoice[];
  survey: SurveyChoice | null;
  roles: Role[];
  areas: Area[];
  schools: AreaSchool[];
};

/** One of five shades, 20% each. */
export const shade = (part: number, total: number) =>
  total ? Math.min(4, Math.floor((5 * part) / total)) : null;
