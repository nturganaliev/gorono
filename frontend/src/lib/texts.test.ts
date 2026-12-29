import { expect, test } from "vitest";
import ky from "../../messages/ky.json";
import ru from "../../messages/ru.json";
import { fits, flatten, withChanges } from "./texts";

test("every original text fits its own place", () => {
  for (const [key, text] of flatten(ru)) expect(fits(text, text, "ru"), key).toBe(true);
  for (const [key, text] of flatten(ky)) expect(fits(text, text, "ky"), key).toBe(true);
});

test("a text that would break a page does not fit", () => {
  const plural = "{count, plural, one {# школа} other {# школы}}";
  expect(fits("Школ: {count}", plural, "ru")).toBe(true);
  for (const bad of [
    "",
    "  ",
    "Школ",
    "{count} {x}",
    "{count, plural, one {#}}",
    "{count",
    "<b>{count}",
  ]) {
    expect(fits(bad, plural, "ru"), bad).toBe(false);
  }
});

test("changed texts replace the originals, all but the broken and unknown ones", () => {
  const changed = {
    "Nav.login": "Вход",
    "Nav.waiting": "без числа",
    "Nav.gone": "x",
    "__proto__.x": "x",
  };
  const result = withChanges(ru, changed, "ru");
  expect(result.Nav.login).toBe("Вход");
  expect(result.Nav.waiting).toBe(ru.Nav.waiting);
  expect("gone" in result.Nav).toBe(false);
  expect(ru.Nav.login).toBe("Войти");
});
