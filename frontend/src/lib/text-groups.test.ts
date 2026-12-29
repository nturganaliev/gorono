import { expect, test } from "vitest";
import ru from "../../messages/ru.json";
import { GROUPS, placeOf } from "./text-groups";
import { flatten } from "./texts";

const HELD: string[] = GROUPS.flatMap(({ parts }) => parts.flatMap(({ holds }) => [...holds]));

test("every text of the site has a place, and no place is empty or named twice", () => {
  const keys = flatten(ru).map(([key]) => key);
  const holds = (held: string, key: string) =>
    held.endsWith(".") ? key.startsWith(held) : key === held;
  for (const key of keys)
    expect(
      HELD.some((held) => holds(held, key)),
      key,
    ).toBe(true);
  for (const held of HELD.filter((one) => one !== "Mail.")) {
    expect(
      keys.some((key) => holds(held, key)),
      held,
    ).toBe(true);
  }
  expect(new Set(HELD).size).toBe(HELD.length);
});

test("a single text can stand elsewhere than its section", () => {
  expect(placeOf("Nav.logout").group.id).toBe("menu");
  expect(placeOf("Nav.login").group.id).toBe("home");
  expect(placeOf("Mail.RESET.body").group.id).toBe("letters");
  expect(placeOf("Nobody.placed").group.id).toBe("common");
});
