import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";
import ru from "../../../messages/ru.json";
import ResultsPage from "@/app/[locale]/admin/results/page";
import AssignmentResultsPage from "@/app/[locale]/admin/results/[id]/page";
import { query, type Results } from "@/lib/results";
import { QuestionResult } from "./question-result";

vi.mock("@/i18n/navigation", () => ({ Link: "a" }));
vi.mock("next/navigation", () => ({ useParams: () => ({ id: "a" }) }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const text = (value: string) => ({ ru: value, ky: "" });
const base: Results = {
  id: "a",
  survey_id: "s",
  code: "p6",
  title: text("Опрос"),
  version_number: 1,
  anonymity_mode: "ANONYMOUS",
  status: "ACTIVE",
  opens_at: "2026-12-28T03:00:00Z",
  due_at: null,
  recipients: 9,
  started: 0,
  submitted: 7,
  overdue: 0,
  detailed: false,
  hidden: "NOT_CLOSED",
  responses: 0,
  questions: [],
};

function show(page: ReactNode, answers: Record<string, unknown> = {}) {
  const requests: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      const path = url.replace(/^.*\/api\/v1/, "");
      requests.push(path);
      return Response.json(answers[path] ?? { items: [], total: 0, page: 1 });
    }),
  );
  render(
    <NextIntlClientProvider locale="ru" messages={ru} timeZone="Asia/Bishkek">
      {page}
    </NextIntlClientProvider>,
  );
  return requests;
}

test("results that are not ready explain why and offer nothing else", async () => {
  const requests = show(<AssignmentResultsPage />, { "/admin/results/a": base });
  await screen.findByText(/Итоги появятся после закрытия/);
  screen.getByText(ru.Results.anonymous);
  expect(screen.queryByRole("search")).toBeNull();
  expect(screen.queryByRole("button")).toBeNull();
  expect(requests).toEqual(["/admin/results/a"]);
});

test("filtering applies to the totals, the people and the downloads", async () => {
  const detailed = { ...base, anonymity_mode: "IDENTIFIED", detailed: true, hidden: null };
  const requests = show(<AssignmentResultsPage />, {
    "/admin/results/a": detailed,
    "/admin/results/a?role=TEACHER": detailed,
    "/admin/schools": [],
  });
  fireEvent.change(await screen.findByLabelText("Должность"), { target: { value: "TEACHER" } });
  fireEvent.click(screen.getByRole("button", { name: ru.Results.apply }));
  await vi.waitFor(() =>
    expect(requests).toContain("/admin/results/a/answers?role=TEACHER&page=1&limit=20"),
  );
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x" }));
  fireEvent.click(await screen.findByRole("button", { name: ru.Results.answersXlsx }));
  const path = "/admin/results/a/export?role=TEACHER&kind=answers&format=xlsx&locale=ru";
  await vi.waitFor(() => expect(requests).toContain(path));
});

test("numbers are written next to the bars", () => {
  const options = [
    { text: text("Да"), count: 2 },
    { text: text("Нет"), count: 1 },
  ];
  const question = { id: "q", type: "SINGLE_CHOICE", text: text("Удобно?"), texts: null } as const;
  show(<QuestionResult question={{ ...question, answered: 3, options }} />);
  screen.getByText("2 · 67%");
  screen.getByText("1 · 33%");
});

test("written answers say when the list is cut", () => {
  const question = { id: "q", type: "LONG_TEXT", text: text("Почему?"), options: [] } as const;
  const { rerender } = render(<div />);
  rerender(
    <NextIntlClientProvider locale="ru" messages={ru}>
      <QuestionResult question={{ ...question, options: [], answered: 5, texts: ["а", "б"] }} />
    </NextIntlClientProvider>,
  );
  screen.getByText(/первые 2 из 5/);
});

test("only values that are set go into the address", () => {
  expect(query({ a: "", b: null, c: "1+1" })).toBe("?c=1%2B1");
  expect(query({})).toBe("");
});

test("the Excel report is downloaded from the list, when there is one", async () => {
  const named = { ...base, id: "n", code: "named", detailed: true, hidden: null };
  const closed = { ...base, id: "c", code: "closed", hidden: null };
  const requests = show(<ResultsPage />, {
    "/admin/results": [base, named, closed],
    "/admin/schools": [],
  });
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: () => "blob:x" }));
  await screen.findByText(ru.Results.NOT_CLOSED_short);
  expect(screen.queryByRole("button", { name: "Excel: p6" })).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Excel: named" }));
  fireEvent.click(screen.getByText(ru.Results.answersXlsx));
  const file = (id: string, kind: string) =>
    `/admin/results/${id}/export?kind=${kind}&format=xlsx&locale=ru`;
  await vi.waitFor(() => expect(requests).toContain(file("n", "answers")));
  fireEvent.click(screen.getByRole("button", { name: "Excel: closed" }));
  await vi.waitFor(() => expect(requests).toContain(file("c", "summary")));
});
