import { defineRouting } from "next-intl/routing";

export const routing = defineRouting({
  locales: ["ru", "ky"],
  defaultLocale: "ru",
});

// Each language is named in itself, so these are not translated.
export const LANGUAGE_NAMES = { ru: "Русский", ky: "Кыргызча" };
