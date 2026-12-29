import type messages from "../../messages/ru.json";
import type { AssignmentStatus } from "./assignment";
import type { SurveySettings, Text } from "./survey";
import type { PublicSchool, Role } from "./types";

type Counts = { recipients: number; submitted: number };

/** Only what the "x of y" message needs. */
export const counts = ({ recipients, submitted }: Counts) => ({ recipients, submitted });

export type AssignmentProgress = Counts & {
  id: string;
  title: Text;
  anonymity_mode: SurveySettings["anonymity_mode"];
  status: AssignmentStatus;
  due_at: string | null;
  can_remind: boolean;
};

type Person = {
  user_id: string;
  last_name: string;
  first_name: string;
  middle_name: string;
  role: Role;
};

export type AssignmentPeople = AssignmentProgress & {
  people: (Person & { progress: keyof typeof messages.Progress })[];
};
export type StaffMember = Person & Counts;
export type SchoolProgress = Counts & { school: PublicSchool | null };

export type CurrentSurvey = AssignmentProgress & {
  survey_id: string;
  opens_at: string;
  schools: number;
  roles: Role[];
};

export type Overview = {
  active_schools: number;
  staffed_schools: number;
  staff: number;
  waiting: number;
  invited: number;
  surveys: CurrentSurvey[];
  planned: CurrentSurvey[];
  ready: { survey_id: string; title: Text }[];
  schools: SchoolProgress[];
};

export type Notification = {
  id: string;
  type: "SURVEY_ASSIGNED" | "SURVEY_REMINDER";
  assignment_id: string;
  title: Text;
  created_at: string;
  is_read: boolean;
};
