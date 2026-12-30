import type messages from "../../messages/ru.json";
import type { routing } from "@/i18n/routing";
import type { Category } from "./categories";

export type Language = (typeof routing.locales)[number];
export type Text = Record<Language, string>;
export type QuestionType = keyof typeof messages.QuestionType;
export type Option = {
  id: string;
  text: Text;
  /** Only in the editor (see `withPoints`); null while the field is empty. */
  points?: number | null;
  /** Only in the editor of a test. */
  correct?: boolean;
};
export type Question = {
  id: string;
  type: QuestionType;
  text: Text;
  hint: Text;
  required: boolean;
  options: Option[];
  /** For answers that go in order: where the good ones are. */
  scale?: Scale | null;
  /** Even if the survey shuffles the options. */
  keep_order?: boolean;
};
export type Scale = keyof typeof messages.Scale;
export type Section = { id: string; title: Text; description: Text; questions: Question[] };
export type Content = {
  languages: Language[];
  title: Text;
  description: Text;
  /** The server gives every person another order. */
  shuffle_options?: boolean;
  sections: Section[];
};

export type SurveySettings = {
  code: string;
  kind: keyof typeof messages.SurveyKind;
  anonymity_mode: keyof typeof messages.Anonymity;
  category_id: string | null;
};
export type SurveySummary = SurveySettings & {
  id: string;
  title: Text;
  assessment_type: AssessmentType;
  category: Category | null;
  status: keyof typeof messages.SurveyStatus;
  has_unpublished_changes: boolean;
  can_unpublish: boolean;
  versions: {
    version_number: number;
    created_at: string;
    anonymity_mode: SurveySettings["anonymity_mode"];
  }[];
};
/** Scores by option id. The server never sends them to those who answer. */
export type Marking = TestRules & { points: Record<string, number>; correct: string[] };
/** How a test is counted, and whether its correct answers are shown afterwards. */
export type TestRules = { partial_credit: boolean; review: keyof typeof messages.Review };
export type AssessmentType = "SURVEY" | "TEST";
export type Survey = Omit<SurveySummary, "title" | "can_unpublish"> & {
  /** What keeps the saved draft from being published. */
  problems: Problem[];
  revision: number;
  content: Content;
  marking: Marking;
};
export type Version = {
  version_number: number;
  created_at: string;
  anonymity_mode: SurveySettings["anonymity_mode"];
  content: Content;
};
export type Problem = {
  code: keyof typeof messages.Problems;
  section_id: string | null;
  question_id: string | null;
};

export const QUESTION_TYPES: QuestionType[] = [
  "SHORT_TEXT",
  "LONG_TEXT",
  "SINGLE_CHOICE",
  "DROPDOWN",
  "MULTIPLE_CHOICE",
];
export const isChoice = (type: QuestionType) => type !== "SHORT_TEXT" && type !== "LONG_TEXT";

/** Only one answer can be better or worse than another. */
export const canHaveScale = (type: QuestionType) => type === "SINGLE_CHOICE" || type === "DROPDOWN";

/** The editor keeps the marking with the options, so that they are moved and copied together. */
export const withMarking = ({ content, marking }: Survey): Content => ({
  ...content,
  sections: content.sections.map((section) => ({
    ...section,
    questions: section.questions.map((question) => ({
      ...question,
      options: question.options.map((option) => ({
        ...option,
        ...(option.id in marking.points && { points: marking.points[option.id] }),
        ...(marking.correct.includes(option.id) && { correct: true }),
      })),
    })),
  })),
});

export const hasPoints = ({ type, options }: Question) =>
  canHaveScale(type) && options.some(({ points }) => points !== undefined);

/** The reverse: the content as the server knows it, and the marking apart from it. */
export function splitMarking(edited: Content) {
  const points: Marking["points"] = {};
  const correct: string[] = [];
  const sections = edited.sections.map((section) => ({
    ...section,
    questions: section.questions.map((question) => ({
      ...question,
      options: question.options.map(({ points: value, correct: isCorrect, ...option }) => {
        if (canHaveScale(question.type) && typeof value === "number") points[option.id] = value;
        if (isCorrect) correct.push(option.id);
        return option;
      }),
    })),
  }));
  return { content: { ...edited, sections }, points, correct };
}

/** A random UUID. Browsers offer randomUUID only over HTTPS and on localhost. */
export function newId() {
  if (typeof crypto.randomUUID === "function") return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6]! & 0x0f) | 0x40;
  bytes[8] = (bytes[8]! & 0x3f) | 0x80;
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return hex.replace(/^(.{8})(.{4})(.{4})(.{4})/, "$1-$2-$3-$4-");
}
export const emptyText = (): Text => ({ ru: "", ky: "" });
export const newOption = (): Option => ({ id: newId(), text: emptyText() });
export const newQuestion = (): Question => ({
  id: newId(),
  type: "SHORT_TEXT",
  text: emptyText(),
  hint: emptyText(),
  required: true,
  options: [],
});
export const newTestQuestion = (): Question => ({
  ...newQuestion(),
  type: "SINGLE_CHOICE",
  options: [newOption(), newOption(), newOption(), newOption()],
});
export const newSection = (): Section => ({
  id: newId(),
  title: emptyText(),
  description: emptyText(),
  questions: [],
});
export const copyQuestion = (question: Question): Question => ({
  ...question,
  id: newId(),
  options: question.options.map((option) => ({ ...option, id: newId() })),
});

/** The reader's language if the survey has it, otherwise the survey's own. */
export function languageFor(content: Content, locale: Language): Language {
  return content.languages.includes(locale) ? locale : (content.languages[0] ?? locale);
}

export const anyText = (text: Text, locale: Language) => text[locale] || text.ru || text.ky;

export function moved<T>(items: T[], index: number, step: -1 | 1): T[] {
  const target = index + step;
  const [a, b] = [items[index], items[target]];
  if (a === undefined || b === undefined) return items;
  return items.map((item, i) => (i === index ? b : i === target ? a : item));
}

/** Moves a question, crossing into the neighbouring section at either end. */
export function moveQuestion(sections: Section[], questionId: string, step: -1 | 1): Section[] {
  const from = sections.findIndex((s) => s.questions.some((q) => q.id === questionId));
  const section = sections[from];
  if (!section) return sections;
  const index = section.questions.findIndex((q) => q.id === questionId);
  const question = section.questions[index];
  if (!question) return sections;
  if (section.questions[index + step]) {
    return sections.map((s) =>
      s === section ? { ...s, questions: moved(s.questions, index, step) } : s,
    );
  }
  const neighbour = sections[from + step];
  if (!neighbour) return sections;
  return sections.map((s) => {
    if (s === section) return { ...s, questions: s.questions.filter((q) => q !== question) };
    if (s !== neighbour) return s;
    const questions = step === 1 ? [question, ...s.questions] : [...s.questions, question];
    return { ...s, questions };
  });
}

/** Puts pasted lines into consecutive options of one language, adding options as needed. */
export function pasteOptions(
  options: Option[],
  start: number,
  language: Language,
  pasted: string,
): Option[] {
  const lines = pasted
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);
  const result = [...options];
  lines.forEach((line, offset) => {
    const option = result[start + offset] ?? newOption();
    result[start + offset] = { ...option, text: { ...option.text, [language]: line } };
  });
  return result;
}

/** One row of an Excel file with questions, and what would become of it. */
export type ImportedRow = {
  number: number;
  text: Text;
  options: Text[];
  type: QuestionType;
  required: boolean;
  /** Only if the category has a column for it. */
  section: Text | null;
  points: number[];
  /** The places of the correct options in a test. */
  correct: number[];
  problems: (Problem["code"] | keyof typeof messages.QuestionImport.problem)[];
  state: keyof typeof messages.QuestionImport.state | "INVALID";
};
export type QuestionCheck = { digest: string; revision: number; rows: ImportedRow[] };
export type QuestionsImported = {
  survey: Survey;
  total: number;
  imported: number;
  skipped: number;
};

/** Text, one option id, or several option ids, by question id. */
export type Answers = Record<string, string | string[]>;
