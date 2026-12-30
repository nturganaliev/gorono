import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";
import ru from "../../../messages/ru.json";
import ResultsPage from "@/app/[locale]/admin/results/page";
import AssignmentResultsPage from "@/app/[locale]/admin/results/[id]/page";
import { query, type QuestionResults, type Results } from "@/lib/results";
import { SurveyForm } from "@/components/survey/survey-form";
import { newQuestion, newSection } from "@/lib/survey";
import { AnswersBoard } from "./answers-board";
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
  assessment_type: "SURVEY",
  anonymity_mode: "ANONYMOUS",
  channel: "ACCOUNTS",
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
  average: null,
  districts: [],
  earlier: [],
  compared_with: null,
};
const plain = {
  scale: null,
  leading: [],
  before: null,
  right: null,
  average_points: null,
  maximum_points: null,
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
    { id: "y", text: text("Да"), count: 2, points: null, correct: null },
    { id: "n", text: text("Нет"), count: 1, points: null, correct: null },
  ];
  const question = {
    id: "q",
    type: "SINGLE_CHOICE",
    text: text("Удобно?"),
    texts: null,
    ...plain,
  } as const;
  show(<QuestionResult question={{ ...question, answered: 3, options }} />);
  screen.getByText("2 · 67%");
  screen.getByText("1 · 33%");
});

test("written answers say when the list is cut", () => {
  const question = {
    id: "q",
    type: "LONG_TEXT",
    text: text("Почему?"),
    options: [],
    ...plain,
  } as const;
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

const scaled = (id: string, name: string, bad: number, good: number): QuestionResults => ({
  id,
  type: "SINGLE_CHOICE",
  text: text(name),
  answered: bad + good,
  options: [
    { id: `${id}-bad`, text: text("Плохо"), count: bad, points: null, correct: null },
    { id: `${id}-good`, text: text("Хорошо"), count: good, points: null, correct: null },
  ],
  texts: null,
  scale: "BEST_LAST",
  leading: [`${id}-good`],
  before: null,
  right: null,
  average_points: null,
  maximum_points: null,
});

test("each question gets the picture that suits its type", async () => {
  const place = (id: string, name: string) => ({ id, parent_id: "o", name_ru: name, name_ky: "" });
  const heat = { ...scaled("q1", "Тепло?", 1, 3), before: { answered: 4, count: 4 } };
  const internet = scaled("q2", "Есть интернет?", 3, 1);
  const free: QuestionResults = {
    ...plain,
    id: "q3",
    type: "LONG_TEXT",
    text: text("Что изменить?"),
    answered: 1,
    options: [],
    texts: ["Крышу"],
  };
  const old = { id: "old", title: text("Опрос"), opened_at: "2025-12-01T00:00:00Z" };
  const older = { ...old, id: "older", opened_at: "2024-12-01T00:00:00Z" };
  const results: Results = {
    ...base,
    hidden: null,
    questions: [heat, internet, free],
    districts: [
      { place: place("a", "Ближний"), responses: 2, shares: { q1: { answered: 2, count: 1 } } },
      { place: place("b", "Дальний"), responses: 2, shares: { q1: { answered: 2, count: 2 } } },
    ],
    earlier: [old, older],
    compared_with: "old",
  };
  const onCompare = vi.fn();
  show(<AnswersBoard results={results} onCompare={onCompare} />);
  expect(screen.getByRole("status").textContent).toBe(
    "Главное. Хуже всего: «Есть интернет?» — 25% хороших ответов. Лучше всего: «Тепло?» — 75%.",
  );
  // Both questions have the same answers, so one legend serves them.
  expect(screen.getAllByText("Плохо", { selector: ".legend span" })).toHaveLength(1);
  const parts = document.querySelectorAll<HTMLElement>("details:first-of-type .parts > span");
  expect([...parts].map(({ dataset, title }) => [dataset.tint, title])).toEqual([
    ["bad-2", "Плохо: 1 · 25%"],
    ["good-2", "Хорошо: 3 · 75%"],
  ]);
  screen.getByText("Крышу");
  const row = screen.getByRole("row", { name: /Тепло/ });
  expect(row.textContent).toBe("Тепло?50%100%");
  screen.getByText(
    (_, node) => node?.className === "value" && node.textContent === "100% → 75% −25",
  );
  screen.getByText(ru.Results.isNew); // the second question was not there before
  fireEvent.change(screen.getByLabelText(ru.Results.compareWith), { target: { value: "older" } });
  expect(onCompare).toHaveBeenCalledWith("older");
});

test("a survey without marked answers says nothing about good and bad", () => {
  const question = { ...scaled("q", "Чей класс?", 3, 1), scale: null, leading: ["q-bad"] };
  show(<AnswersBoard results={{ ...base, questions: [question] }} onCompare={() => {}} />);
  expect(screen.queryByText(/Главное/)).toBeNull();
  screen.getByText("75%", { selector: "summary .value" });
  expect(screen.getByText(ru.Results.setScales).getAttribute("href")).toBe("/admin/surveys/s");
  screen.getByText(ru.Results.noEarlier);
});

test("an average result is shown only when the survey has points", async () => {
  const open: Results = { ...base, status: "CLOSED", hidden: null };
  show(<AssignmentResultsPage />, { "/admin/results/a": open });
  await screen.findByText(ru.Results.download);
  expect(screen.queryByText(ru.Results.average)).toBeNull();
  cleanup();
  const average = { responses: 7, points: 8.1, maximum: 12, percent: 67.5 };
  show(<AssignmentResultsPage />, { "/admin/results/a": { ...open, average } });
  await screen.findByText(ru.Results.average);
  screen.getByText(/^67,5%/);
  screen.getByText(/^В среднем 8,1 из 12 баллов/);
});

test("a test shows how many were right and which options are correct", () => {
  const answered = (id: string, name: string, count: number): QuestionResults => ({
    ...scaled(id, name, 4 - count, count),
    scale: null,
    right: { answered: 5, count },
    options: [
      { id: `${id}-a`, text: text("Три"), count: 4 - count, points: null, correct: false },
      { id: `${id}-b`, text: text("Четыре"), count, points: null, correct: true },
    ],
  });
  const results: Results = {
    ...base,
    assessment_type: "TEST",
    hidden: null,
    responses: 5,
    questions: [answered("q1", "Лёгкий?", 4), answered("q2", "Трудный?", 1)],
  };
  show(<AnswersBoard results={results} onCompare={() => {}} />);
  // Out of all five who took the test, though only four answered each question.
  expect(screen.getByText("Лёгкий?").closest("summary")!.textContent).toContain("80%");
  expect(screen.getByText("Трудный?").closest("summary")!.textContent).toContain("20%");
  screen.getByText(/Труднее всего: «Трудный\?» — верно ответили 20%/);
  expect(screen.getAllByText(new RegExp(ru.Results.correctOption))).toHaveLength(2);
  expect(screen.queryByText(ru.Results.noScales)).toBeNull();
});

test("a finished test shows the correct options next to the chosen ones", () => {
  const options = ["Три", "Четыре", "Пять"].map((name) => ({ id: name, text: text(name) }));
  const question = { ...newQuestion(), type: "SINGLE_CHOICE" as const, options };
  const content = {
    languages: ["ru" as const],
    title: text("Тест"),
    description: text(""),
    sections: [{ ...newSection(), questions: [question] }],
  };
  const answers = { [question.id]: "Три" };
  const label = (name: string) => screen.getByRole("radio", { name: new RegExp(name) });
  show(<SurveyForm content={content} language="ru" answers={answers} />);
  expect(screen.queryByText(/✓|✗/)).toBeNull();
  cleanup();
  show(<SurveyForm content={content} language="ru" answers={answers} correct={["Четыре"]} />);
  expect(label("Три").closest("label")!.textContent).toContain(ru.My.mistake);
  expect(label("Четыре").closest("label")!.textContent).toContain(ru.My.correct);
  expect(label("Пять").closest("label")!.textContent).toBe("Пять");
});
