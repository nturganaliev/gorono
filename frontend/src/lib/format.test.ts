import { expect, test } from "vitest";
import { momentFrom } from "@/components/assignment/moment-fields";
import { formatDateTime, timeValue } from "./format";

test("shows UTC timestamps in Bishkek time, day first", () => {
  expect(formatDateTime("2026-12-23T19:05:00Z")).toBe("24.12.2026, 01:05");
});

test("a moment is entered in Bishkek time, and one that was not touched is not sent", () => {
  const old = "2026-12-30T17:59:59Z";
  expect(timeValue(old)).toBe("23:59");
  expect(timeValue("2026-12-30T18:00:00Z")).toBe("00:00");
  const values = { due_date: "2026-12-30", due_time: "23:59" };
  expect(momentFrom(values, "due", old)).toBeNull();
  expect(momentFrom({ ...values, due_time: "18:00" }, "due", old)).toBe(
    "2026-12-30T18:00:00+06:00",
  );
  expect(momentFrom({}, "opens", old)).toBeNull(); // switched off
});
