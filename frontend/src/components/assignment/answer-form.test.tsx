import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import ru from "../../../messages/ru.json";
import type { MyAssignmentDetail } from "@/lib/assignment";
import { newOption, newQuestion, newSection } from "@/lib/survey";
import { AnswerForm } from "./answer-form";

Element.prototype.scrollIntoView = () => {};

const text = (value: string) => ({ ru: value, ky: "" });
const name = { ...newQuestion(), text: text("Имя") };
const [a, b] = ["А", "Б"].map((label) => ({ ...newOption(), text: text(label) }));
const many = {
  ...newQuestion(),
  type: "MULTIPLE_CHOICE" as const,
  text: text("Темы"),
  options: [a!, b!],
};
const base: MyAssignmentDetail = {
  id: "x",
  title: text("Опрос"),
  assessment_type: "SURVEY",
  review: null,
  anonymity_mode: "IDENTIFIED",
  status: "ACTIVE",
  due_at: null,
  attempts_used: 1,
  progress: "ASSIGNED",
  can_answer: true,
  draft: {},
  seconds_left: null,
  grace_seconds: 300,
  responses: [],
  content: {
    languages: ["ru"],
    title: text("Опрос"),
    description: text(""),
    sections: [{ ...newSection(), questions: [name, many] }],
  },
};

let requests: { path: string; body: unknown }[];
let answer: [number, unknown];
const submitted = vi.fn();

beforeEach(() => {
  requests = [];
  answer = [200, null];
  submitted.mockClear();
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: { body: string }) => {
      requests.push({ path: url.replace(/^.*\/api\/v1/, ""), body: JSON.parse(init.body) });
      return Response.json(answer[1], { status: answer[0] });
    }),
  );
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function show(assignment: MyAssignmentDetail) {
  render(
    <NextIntlClientProvider locale="ru" messages={ru}>
      <AnswerForm assignment={assignment} onSubmitted={submitted} />
    </NextIntlClientProvider>,
  );
  fireEvent.change(screen.getByLabelText(/^Имя/), { target: { value: "Айгуль" } });
  fireEvent.click(screen.getByLabelText("Б"));
  fireEvent.click(screen.getByLabelText("А"));
  fireEvent.click(screen.getByLabelText("Б"));
}
const body = { attempt: 2, answers: { [name.id]: "Айгуль", [many.id]: [a!.id] } };

test("answers are saved as a draft, then submitted", async () => {
  show(base);
  await vi.advanceTimersByTimeAsync(2000);
  await vi.waitFor(() => screen.getByText(ru.My.saved));
  expect(requests).toEqual([{ path: "/assignments/x/draft", body }]);
  fireEvent.click(screen.getByRole("button", { name: ru.My.submit }));
  await vi.waitFor(() => expect(submitted).toHaveBeenCalled());
  expect(requests[1]).toEqual({ path: "/assignments/x/submit", body });
});

test("an anonymous draft never leaves the browser", async () => {
  show({ ...base, anonymity_mode: "ANONYMOUS" });
  screen.getByText(ru.My.anonymous);
  await vi.advanceTimersByTimeAsync(10_000);
  expect(requests).toEqual([]);

  // So leaving through a link in the page has to be confirmed.
  const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
  const link = document.body.appendChild(document.createElement("a"));
  link.href = "/ru";
  expect(fireEvent.click(link)).toBe(false);
  expect(confirm).toHaveBeenCalledOnce();
  link.remove();
});

test("a missing answer is marked at its question until it is changed", async () => {
  answer = [
    422,
    { code: "answers_invalid", details: [{ question_id: name.id, code: "required" }] },
  ];
  show(base);
  fireEvent.click(screen.getByRole("button", { name: ru.My.submit }));
  await vi.waitFor(() => screen.getByText(ru.My.required));
  const input = screen.getByLabelText(/^Имя/);
  await vi.waitFor(() => expect(document.activeElement).toBe(input));
  expect(submitted).not.toHaveBeenCalled();
  fireEvent.change(input, { target: { value: "Бакыт" } });
  expect(screen.queryByText(ru.My.required)).toBeNull();
});

test("when the time runs out the page says so and still lets the answer go for a while", () => {
  show({ ...base, due_at: "2026-12-30T12:00:00Z", seconds_left: 60 });
  screen.getByText(/Ответить можно до 30\.12\.2026, 18:00/);
  expect(screen.queryByText(/Время вышло/)).toBeNull();
  act(() => void vi.advanceTimersByTime(60_000));
  screen.getByText(/Время вышло\. Отправьте ответ до 18:05/);
  expect((screen.getByRole("button", { name: ru.My.submit }) as HTMLButtonElement).disabled).toBe(
    false,
  );
  act(() => void vi.advanceTimersByTime(300_000));
  screen.getByText(ru.My.ended);
  expect(screen.queryByText(/Время вышло/)).toBeNull();
});
