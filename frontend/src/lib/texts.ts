import { createTranslator } from "next-intl";
import type ru from "../../messages/ru.json";
import type { Language } from "./survey";

export type Messages = typeof ru;
/** Texts by their full key, such as "Nav.login". */
export type Texts = Record<string, string>;
type Tree = { [key: string]: Tree | string };

export function flatten(tree: Tree, prefix = ""): [key: string, text: string][] {
  return Object.entries(tree).flatMap(([key, value]) =>
    typeof value === "string"
      ? [[prefix + key, value] as [string, string]]
      : flatten(value, `${prefix}${key}.`),
  );
}

/** The names of the parts the site fills in: {count}, {name}. */
export const places = (text: string) =>
  [...new Set([...text.matchAll(/\{\s*(\w+)\s*[,}]/g)].map(([, name]) => name!))].sort();

/** Whether the site can show this text where the original stood. */
export function fits(text: string, original: string, locale: Language): boolean {
  const names = places(original);
  if (!text.trim() || String(places(text)) !== String(names)) return false;
  let good = true;
  const t = createTranslator({
    locale,
    messages: { text },
    onError: () => (good = false),
    getMessageFallback: () => "",
  });
  t("text", Object.fromEntries(names.map((name) => [name, 1])));
  return good;
}

/** Puts the changed texts in. One that no longer fits, after an update of the site, is left out. */
export function withChanges(messages: Messages, changed: Texts, locale: Language): Messages {
  const result = structuredClone(messages) as Tree;
  for (const [key, original] of flatten(messages)) {
    if (!Object.hasOwn(changed, key) || !fits(changed[key]!, original, locale)) continue;
    const path = key.split(".");
    const last = path.pop()!;
    const parent = path.reduce((tree, name) => tree[name] as Tree, result);
    parent[last] = changed[key]!;
  }
  return result as Messages;
}
