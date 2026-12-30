import type { Language } from "./survey";

/** Which columns the Excel table of a category has. */
export type QuestionTemplate = {
  options: number;
  all_options: boolean;
  /** For A, B, C and so on; empty if points are not counted. */
  points: number[];
  section: boolean;
  required: boolean;
  types: boolean;
};
export type Category = {
  id: string;
  name_ru: string;
  name_ky: string;
  description_ru: string;
  description_ky: string;
  template: QuestionTemplate;
  is_active: boolean;
};
export type CategoryItem = Category & { survey_count: number };

export const LETTERS = "ABCDEFGHIJ";
export const NEW_TEMPLATE: QuestionTemplate = {
  options: 4,
  all_options: false,
  points: [],
  section: false,
  required: false,
  types: false,
};

export const categoryName = (category: Category, locale: Language) =>
  locale === "ky" ? category.name_ky : category.name_ru;
export const categoryText = (category: Category, locale: Language) =>
  locale === "ky" ? category.description_ky : category.description_ru;

/** Such as «A — 0, B — 1»; a letter and its points stay on one line. */
export const pointsLine = (points: number[]) =>
  points.map((value, index) => `${LETTERS[index]}\u00a0—\u00a0${value}`).join(", ");

/** Points for another number of options: the known ones stay, the new ones grow by one. */
export function resizePoints(points: number[], options: number) {
  const next = points.slice(0, options);
  while (next.length < options) next.push(next.length ? next.at(-1)! + 1 : 0);
  return next;
}
