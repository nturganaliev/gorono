import type { IconName } from "@/components/icon";

/**
 * Where the texts stand, for the page that changes them. A part holds whole sections of the
 * messages ("Login.") or single texts ("App.short"), and the longest match wins.
 */
export const GROUPS = [
  {
    id: "menu",
    icon: "menu",
    parts: [
      { title: "Texts.parts.logo", holds: ["App.short", "App.place"] },
      { title: "Texts.parts.menu", holds: ["Nav."] },
      { title: "Texts.parts.flags", holds: ["Language."] },
    ],
  },
  {
    id: "home",
    icon: "overview",
    parts: [
      {
        title: "Texts.parts.front",
        holds: ["App.slogan", "App.purpose", "Nav.login", "Nav.register"],
      },
      { title: "Texts.parts.welcome", holds: ["Home."] },
      { title: "Texts.parts.overview", holds: ["Overview.", "Today."] },
      { title: "Nav.areas", holds: ["Areas."] },
      { title: "Texts.parts.browser", holds: ["App.name", "App.description"] },
    ],
  },
  {
    id: "entry",
    icon: "logout",
    parts: [
      { title: "Login.title", holds: ["Login."] },
      { title: "Register.title", holds: ["Register."] },
      { title: "CheckMail.title", holds: ["CheckMail."] },
      { title: "Verify.title", holds: ["Verify."] },
      { title: "Forgot.title", holds: ["Forgot."] },
      { title: "Reset.title", holds: ["Reset."] },
      { title: "Texts.parts.rules", holds: ["PasswordRules."] },
      { title: "SecondStep.title", holds: ["SecondStep."] },
    ],
  },
  {
    id: "mine",
    icon: "answered",
    parts: [
      { title: "My.title", holds: ["My."] },
      { title: "School.title", holds: ["School."] },
      { title: "Texts.parts.progress", holds: ["Progress."] },
    ],
  },
  {
    id: "surveys",
    icon: "surveys",
    parts: [
      { title: "Surveys.title", holds: ["Surveys."] },
      { title: "Categories.title", holds: ["Categories."] },
      { title: "Texts.parts.editor", holds: ["Editor."] },
      { title: "Texts.parts.problems", holds: ["Problems."] },
      { title: "QuestionImport.title", holds: ["QuestionImport."] },
      { title: "Assign.title", holds: ["Assign."] },
      { title: "Assign.publicLink", holds: ["Public."] },
      {
        title: "Texts.parts.kinds",
        holds: [
          "AssessmentType.",
          "Review.",
          "QuestionType.",
          "Scale.",
          "SurveyKind.",
          "Anonymity.",
          "SurveyStatus.",
          "AssignmentStatus.",
        ],
      },
    ],
  },
  { id: "results", icon: "results", parts: [{ title: "Results.title", holds: ["Results."] }] },
  {
    id: "users",
    icon: "users",
    parts: [
      { title: "Users.title", holds: ["Users."] },
      { title: "Nav.import", holds: ["Import.", "Passwords."] },
      { title: "Texts.parts.roles", holds: ["Roles.", "UserStatus."] },
    ],
  },
  {
    id: "schools",
    icon: "schools",
    parts: [
      { title: "Schools.title", holds: ["Schools."] },
      { title: "Texts.parts.places", holds: ["Places."] },
      { title: "Map.title", holds: ["Map."] },
    ],
  },
  {
    id: "account",
    icon: "account",
    parts: [
      { title: "Account.title", holds: ["Account."] },
      { title: "Notifications.title", holds: ["Notifications."] },
    ],
  },
  {
    id: "settings",
    icon: "settings",
    parts: [
      { title: "Settings.title", holds: ["Settings."] },
      { title: "Texts.title", holds: ["Texts."] },
      { title: "Audit.title", holds: ["Audit.", "Actions."] },
    ],
  },
  {
    id: "common",
    icon: "list",
    parts: [
      { title: "Texts.parts.buttons", holds: ["Common.", "App.loading", "Pages."] },
      { title: "Texts.parts.fields", holds: ["Fields."] },
      { title: "Texts.parts.toasts", holds: ["Toast."] },
      { title: "Texts.parts.errors", holds: ["Errors.", "NotFound.", "PageError."] },
    ],
  },
  { id: "letters", icon: "invited", parts: [{ title: "Texts.letters", holds: ["Mail."] }] },
] as const satisfies {
  id: string;
  icon: IconName;
  parts: { title: string; holds: string[] }[];
}[];

export type Group = (typeof GROUPS)[number];
export type GroupId = Group["id"];
export type Part = Group["parts"][number];
export type Place = { group: Group; part: Part; order: number };

const PLACES = GROUPS.flatMap((group) =>
  group.parts.flatMap((part) => part.holds.map((held) => ({ group, part, held: held as string }))),
).map((place, order) => ({ ...place, order }));

/** A text of a section nobody has placed yet is shown among the common ones. */
export function placeOf(key: string): Place {
  const [found] = PLACES.filter(
    ({ held }) => key === held || (held.endsWith(".") && key.startsWith(held)),
  ).sort((a, b) => b.held.length - a.held.length);
  return found ?? PLACES.find(({ held }) => held === "Common.")!;
}
