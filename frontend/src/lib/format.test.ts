import { expect, test } from "vitest";
import { formatDateTime } from "./format";

test("shows UTC timestamps in Bishkek time, day first", () => {
  expect(formatDateTime("2026-12-23T19:05:00Z")).toBe("24.12.2026, 01:05");
});
