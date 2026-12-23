import { expect, test } from "vitest";
import ky from "../../messages/ky.json";
import ru from "../../messages/ru.json";

function flatten(value: unknown, prefix = ""): [string, unknown][] {
  if (typeof value !== "object" || value === null) return [[prefix, value]];
  return Object.entries(value).flatMap(([key, child]) => flatten(child, `${prefix}.${key}`));
}

test("ru and ky have the same keys and no empty text", () => {
  const [ruEntries, kyEntries] = [flatten(ru), flatten(ky)];
  expect(kyEntries.map(([key]) => key).sort()).toEqual(ruEntries.map(([key]) => key).sort());
  for (const [key, text] of [...ruEntries, ...kyEntries]) expect(text, key).toBeTruthy();
});
