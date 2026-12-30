import type messages from "../../messages/ru.json";

export type Role = keyof typeof messages.Roles;
export type RespondentRole = Exclude<Role, "GORONO_ADMIN">;
export type UserStatus = keyof typeof messages.UserStatus;

export const RESPONDENT_ROLES: RespondentRole[] = [
  "TEACHER",
  "SCHOOL_DEPUTY",
  "SCHOOL_DIRECTOR",
  "SCHOOL_ORGANIZER",
  "DEVELOPMENT_SPECIALIST",
];
export const ROLES: Role[] = [...RESPONDENT_ROLES, "GORONO_ADMIN"];
export const hasSchool = (role: Role) =>
  role !== "GORONO_ADMIN" && role !== "DEVELOPMENT_SPECIALIST";
export const USER_STATUSES: UserStatus[] = [
  "PENDING_APPROVAL",
  "ACTIVE",
  "SUSPENDED",
  "REJECTED",
  "EMAIL_UNVERIFIED",
];

export type PublicSchool = {
  id: string;
  name_ru: string;
  name_ky: string;
  place_id: string | null;
};

/** The address holds the street and house; the rest comes from the place. */
export type SchoolChoice = PublicSchool & { address: string };

export type School = SchoolChoice & {
  code: string;
  is_active: boolean;
  /** Only in the list of the administrator. */
  staff_count: number;
};

export type User = {
  id: string;
  email: string;
  last_name: string;
  first_name: string;
  middle_name: string;
  preferred_locale: "ru" | "ky";
  status: UserStatus;
  mfa_enabled: boolean;
  second_step_on: boolean;
  /** These three only for the signed-in person. */
  asks_second_step?: boolean;
  /** A phone must be connected before anything else. */
  needs_second_step?: boolean;
  /** The setting for all administrators decides. */
  second_step_locked?: boolean;
  is_invited: boolean;
  must_change_password: boolean;
  can_be_deleted: boolean;
  /** Made on the server: nobody else changes this account. */
  is_first_admin: boolean;
  membership: { role: Role; school: PublicSchool | null; can_view_answers: boolean } | null;
};

export type Session = { access_token: string; user: User };

export type AuditEvent = {
  id: string;
  created_at: string;
  actor_name: string | null;
  subject_name_ru: string | null;
  subject_name_ky: string | null;
  action: string;
  details: Record<string, unknown>;
};

export type Page<T> = { items: T[]; total: number; page: number };

export const fullName = (user: Pick<User, "last_name" | "first_name" | "middle_name">) =>
  [user.last_name, user.first_name, user.middle_name].filter(Boolean).join(" ");

export const schoolName = (school: PublicSchool, locale: string) =>
  locale === "ky" ? school.name_ky : school.name_ru;

export type ImportProblem = keyof typeof messages.Import.problem;

export type ImportRow = {
  number: number;
  name: string;
  role: string;
  school: string;
  email: string;
  problems: ImportProblem[];
  person: object | null;
};

/** Shown once; the file is the same list for Excel, in base64. */
export type TemporaryPasswords = {
  people: {
    name: string;
    role: Role;
    school: PublicSchool | null;
    email: string;
    password: string;
  }[];
  file: string;
};
