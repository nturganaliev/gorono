import { hasLocale } from "next-intl";
import { getRequestConfig } from "next-intl/server";
import type { Language } from "@/lib/survey";
import { withChanges, type Texts } from "@/lib/texts";
import { routing } from "./routing";

/** What administrators changed in the texts. Without the backend the original ones are shown. */
async function changedTexts(locale: Language): Promise<Texts> {
  const api = process.env.API_INTERNAL_URL;
  if (!api) return {};
  try {
    const response = await fetch(`${api}/texts?locale=${locale}`, {
      cache: "no-store",
      signal: AbortSignal.timeout(2000),
    });
    return response.ok ? ((await response.json()) as Texts) : {};
  } catch {
    return {};
  }
}

export default getRequestConfig(async ({ requestLocale }) => {
  const requested = await requestLocale;
  const locale = hasLocale(routing.locales, requested) ? requested : routing.defaultLocale;
  const [{ default: messages }, changed] = await Promise.all([
    import(`../../messages/${locale}.json`),
    changedTexts(locale),
  ]);
  return { locale, timeZone: "Asia/Bishkek", messages: withChanges(messages, changed, locale) };
});
