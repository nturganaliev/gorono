import { webcrypto } from "node:crypto";
import { expect, test, vi } from "vitest";
import { moveQuestion, newOption, newQuestion, newSection, pasteOptions } from "./survey";

const [a, b, c] = ["a", "b", "c"].map((id) => ({ ...newQuestion(), id }));
const sections = [
  { ...newSection(), id: "1", questions: [a!, b!] },
  { ...newSection(), id: "2", questions: [c!] },
];
const order = (list: typeof sections) =>
  list.map((s) => s.questions.map((q) => q.id).join("")).join("|");

test("questions move within and between sections", () => {
  expect(order(moveQuestion(sections, "a", 1))).toBe("ba|c");
  expect(order(moveQuestion(sections, "b", 1))).toBe("a|bc");
  expect(order(moveQuestion(sections, "c", -1))).toBe("abc|");
  expect(order(moveQuestion(sections, "a", -1))).toBe("ab|c");
  expect(order(moveQuestion(sections, "c", 1))).toBe("ab|c");
});

test("a pasted list fills options in one language and keeps the other", () => {
  const first = { ...newOption(), text: { ru: "Да", ky: "" } };
  const result = pasteOptions([first], 0, "ky", "Ооба\r\n\r\n  Жок \n");
  expect(result.map((option) => option.text)).toEqual([
    { ru: "Да", ky: "Ооба" },
    { ru: "", ky: "Жок" },
  ]);
  expect(result[0]?.id).toBe(first.id);
});

test("identifiers are made without HTTPS too", () => {
  vi.stubGlobal("crypto", {
    getRandomValues: (bytes: Uint8Array<ArrayBuffer>) => webcrypto.getRandomValues(bytes),
  });
  const { id } = newOption();
  vi.unstubAllGlobals();
  expect(id).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
});
