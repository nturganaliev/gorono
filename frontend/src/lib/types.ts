import type messages from "../../messages/ru.json";

export type Role = keyof typeof messages.Roles;
export type SchoolRole = Exclude<Role, "GORONO_ADMIN">;
export type UserStatus = keyof typeof messages.UserStatus;

export const SCHOOL_ROLES: SchoolRole[] = ["TEACHER", "SCHOOL_DEPUTY", "SCHOOL_DIRECTOR"];
export const ROLES: Role[] = [...SCHOOL_ROLES, "GORONO_ADMIN"];
export const USER_STATUSES: UserStatus[] = [
  "PENDING_APPROVAL",
  "ACTIVE",
  "SUSPENDED",
  "REJECTED",
  "EMAIL_UNVERIFIED",
];

export type PublicSchool = { id: string; name_ru: string; name_ky: string };

export type School = PublicSchool & { code: string; address: string; is_active: boolean };

export type User = {
  id: string;
  email: string;
  last_name: string;
  first_name: string;
  middle_name: string;
  status: UserStatus;
  membership: { role: Role; school: PublicSchool | null } | null;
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

export type Page<T> = { items: T[]; next_cursor: string | null };

export const fullName = (user: User) =>
  [user.last_name, user.first_name, user.middle_name].filter(Boolean).join(" ");

export const schoolName = (school: PublicSchool, locale: string) =>
  locale === "ky" ? school.name_ky : school.name_ru;
