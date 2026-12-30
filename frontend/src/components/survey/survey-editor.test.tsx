import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import ru from "../../../messages/ru.json";
import { newQuestion, newSection, type Survey } from "@/lib/survey";
import { SurveyEditor } from "./survey-editor";

vi.mock("@/i18n/navigation", () => ({ Link: "a" }));

const T = ru.Editor;
const question = { ...newQuestion(), text: { ru: "Ваш стаж?", ky: "" } };
const survey: Survey = {
  id: "s",
  code: "directors",
  kind: "PERIODIC",
  anonymity_mode: "IDENTIFIED",
  category_id: null,
  category: null,
  status: "DRAFT",
  assessment_type: "SURVEY",
  marking: { points: {}, correct: [], partial_credit: false, review: "AFTER_END" },
  revision: 1,
  has_unpublished_changes: true,
  problems: [],
  versions: [],
  content: {
    languages: ["ru"],
    title: { ru: "Опрос", ky: "" },
    description: { ru: "Группа: https://example.org/group", ky: "" },
    sections: [{ ...newSection(), questions: [question] }],
  },
};

// jsdom has no scrolling and no modal dialogs. In new browsers scrollTo returns a promise.
const scrollTo = vi.fn(() => Promise.resolve());
window.scrollTo = scrollTo as unknown as typeof window.scrollTo;
HTMLDialogElement.prototype.showModal = function () {
  this.open = true;
};
HTMLDialogElement.prototype.close = function () {
  this.open = false;
};

let requests: { path: string; body: Record<string, unknown> }[];

function backend(answer: (path: string) => [number, unknown]) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: { body?: string }) => {
      const path = url.replace(/^.*\/admin\/surveys/, "");
      requests.push({ path, body: JSON.parse(init.body ?? "{}") });
      const [status, body] = answer(path);
      return Response.json(body, { status });
    }),
  );
}

beforeEach(() => {
  requests = [];
  render(
    <NextIntlClientProvider locale="ru" messages={ru}>
      <SurveyEditor initial={survey} reload={() => {}} />
    </NextIntlClientProvider>,
  );
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const click = (name: string | RegExp) => fireEvent.click(screen.getByRole("button", { name }));

test("publishing saves first and sends the new revision", async () => {
  backend((path) => [200, { ...survey, revision: 2, status: path ? "PUBLISHED" : "DRAFT" }]);
  click(`${T.edit}: Вопрос 1`);
  fireEvent.change(screen.getByLabelText(T.questionText), { target: { value: "Новый текст" } });
  screen.getByText(new RegExp(T.unsaved));
  click(T.publish);
  await screen.findByText(T.publishText);
  fireEvent.click(screen.getAllByRole("button", { name: T.publish, hidden: true }).at(-1)!);
  await vi.waitFor(() => expect(requests.map((r) => r.path)).toEqual(["/s", "/s/publish"]));
  expect(requests[0]?.body).toMatchObject({
    revision: 1,
    content: { sections: [{ questions: [{ text: { ru: "Новый текст" } }] }] },
  });
  expect(requests[1]?.body).toEqual({ revision: 2 });
});

test("problems name the question and open it", async () => {
  const problem = {
    code: "too_few_options",
    section_id: survey.content.sections[0]?.id,
    question_id: question.id,
  };
  backend(() => [422, { code: "survey_incomplete", details: [problem] }]);
  click(T.publish);
  await screen.findByText(T.publishText);
  fireEvent.click(screen.getAllByRole("button", { name: T.publish, hidden: true }).at(-1)!);
  await screen.findByText(ru.Problems.too_few_options);
  fireEvent.click(screen.getByRole("button", { name: `${T.fix}: Вопрос 1`, hidden: true }));
  expect(screen.queryByText(ru.Problems.too_few_options)).toBeNull();
  screen.getByLabelText(T.questionText);
  screen.getByText(T.unready);
});

test("without questions a pop-up offers to add the first one", async () => {
  const empty = survey.content.sections[0]!;
  const problems = [
    { code: "no_questions", section_id: null, question_id: null },
    { code: "section_empty", section_id: empty.id, question_id: null },
  ];
  backend(() => [200, { ...survey, revision: 2, problems }]);
  click(`${T.remove}: Вопрос 1`);
  click(T.publish);
  await screen.findByText(ru.Problems.no_questions);
  expect(screen.queryByText(ru.Problems.section_empty)).toBeNull(); // the same thing twice
  expect(requests.map((r) => r.path)).toEqual(["/s"]); // saved, not published
  const add = `${T.fix}: ${T.noQuestions}`;
  fireEvent.click(screen.getByRole("button", { name: add, hidden: true }));
  expect(document.activeElement).toBe(screen.getByLabelText(T.questionText));
});

test("adding a language adds its fields and the last one cannot be removed", () => {
  fireEvent.click(screen.getByLabelText("Русский"));
  expect(screen.getByLabelText<HTMLInputElement>("Русский").checked).toBe(true);
  fireEvent.click(screen.getByLabelText("Кыргызча"));
  screen.getByLabelText(`${ru.Surveys.name} · Кыргызча`);
});

test("preview shows the respondent's form with working links", () => {
  click(T.preview);
  screen.getByLabelText(/Ваш стаж/);
  const link = screen.getByRole("link", { name: "https://example.org/group" });
  expect(link.getAttribute("rel")).toContain("noopener");
});

test("closing the preview returns to the same place in the editor", async () => {
  vi.stubGlobal("scrollY", 640);
  click(T.preview);
  screen.getByText(T.previewNote);
  click(T.backToEdit);
  screen.getByRole("button", { name: T.preview });
  await vi.waitFor(() => expect(scrollTo).toHaveBeenLastCalledWith(0, 640));
});

test("questions from Excel are shown first and added when confirmed", async () => {
  const added = { ...newQuestion(), text: { ru: "Из файла?", ky: "" } };
  const row = {
    number: 2,
    text: added.text,
    options: [{ ru: "да", ky: "" }],
    type: "SINGLE_CHOICE",
    required: true,
    section: null,
    points: [0],
    correct: [],
    problems: [],
  };
  const bad = { ...row, number: 3, problems: ["formula", "too_few_options"], state: "INVALID" };
  let rows: object[] = [{ ...row, state: "NEW" }, bad];
  const [section] = survey.content.sections;
  const after = {
    ...survey,
    revision: 3,
    content: {
      ...survey.content,
      sections: [{ ...section!, questions: [question, added] }],
    },
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: { body?: unknown }) => {
      requests.push({ path: url.replace(/^.*\/admin\/surveys/, ""), body: {} });
      if (url.includes("/check?")) return Response.json({ digest: "d1", revision: 2, rows });
      expect(init.body).toBeInstanceOf(File); // the same file again, not what was shown
      return Response.json({ survey: after, total: 1, imported: 1, skipped: 0 });
    }),
  );
  click(T.importQuestions);
  const file = new File(["x"], "q.xlsx");
  const choose = async () => {
    const field = await screen.findByLabelText(ru.QuestionImport.choose);
    fireEvent.change(field, { target: { files: [file] } });
  };
  await choose();
  await screen.findByText(ru.QuestionImport.problem.formula);
  screen.getByText(ru.Problems.too_few_options);
  expect(screen.queryByText(/^Добавить 1 вопрос$/)).toBeNull();

  rows = [{ ...row, state: "NEW" }];
  await choose();
  fireEvent.click(await screen.findByText(/^Добавить 1 вопрос$/));
  await screen.findByText(/Из файла\?/);
  expect(requests.at(-1)!.path).toBe("/s/questions/import?digest=d1&revision=2&with_points=true");
  expect(screen.queryByText(ru.QuestionImport.title)).toBeNull();
});

test("points stay with their options and are sent apart from the questions", async () => {
  backend(() => [200, survey]);
  click(/^Изменить: Вопрос 1/);
  fireEvent.change(screen.getByLabelText(T.type), { target: { value: "SINGLE_CHOICE" } });
  expect(screen.queryByLabelText(/^Баллы: /)).toBeNull();
  fireEvent.click(screen.getByRole("checkbox", { name: new RegExp(`^${T.points}`) }));
  click(T.addOption);
  const values = () =>
    screen.getAllByLabelText(/^Баллы: /).map((field) => (field as HTMLInputElement).value);
  expect(values()).toEqual(["0", "1", ""]);
  fireEvent.change(screen.getByLabelText("Баллы: Вариант 3"), { target: { value: "7" } });
  click(`${T.up}: Вариант 3`);
  expect(values()).toEqual(["0", "7", "1"]);

  click(T.save);
  await screen.findByText(new RegExp(T.saved));
  const { content, marking } = requests[0]!.body as {
    content: Survey["content"];
    marking: { points: Record<string, number> };
  };
  const options = content.sections[0]!.questions[0]!.options;
  expect(options.map(({ id }) => marking.points[id])).toEqual([0, 7, 1]);
  expect(JSON.stringify(content)).not.toContain("points");
});

test("a question can keep its order only when the survey shuffles the options", async () => {
  backend(() => [200, survey]);
  click(/^Изменить: Вопрос 1/);
  fireEvent.change(screen.getByLabelText(T.type), { target: { value: "MULTIPLE_CHOICE" } });
  const keep = () => screen.queryByRole("checkbox", { name: new RegExp(`^${T.keepOrder}`) });
  expect(keep()).toBeNull();
  fireEvent.click(screen.getByRole("checkbox", { name: new RegExp(`^${T.shuffle}`) }));
  fireEvent.click(keep()!);
  click(T.save);
  await screen.findByText(new RegExp(T.saved));
  const { content } = requests[0]!.body as { content: Survey["content"] };
  expect(content.shuffle_options).toBe(true);
  expect(content.sections[0]!.questions[0]!.keep_order).toBe(true);
});

test("correct answers of a test are marked in the editor and sent apart from the questions", async () => {
  cleanup();
  backend(() => [200, { ...survey, assessment_type: "TEST" }]);
  const empty = { ...survey.content, sections: [newSection()] };
  render(
    <NextIntlClientProvider locale="ru" messages={ru}>
      <SurveyEditor
        initial={{ ...survey, assessment_type: "TEST", content: empty }}
        reload={() => {}}
      />
    </NextIntlClientProvider>,
  );
  expect(screen.queryByLabelText(T.anonymity)).toBeNull();
  click(T.addQuestion);
  const types = [...(screen.getByLabelText(T.type) as HTMLSelectElement).options];
  expect(types.map(({ value }) => value)).toEqual(["SINGLE_CHOICE", "DROPDOWN", "MULTIPLE_CHOICE"]);
  expect(screen.queryByLabelText(T.scale)).toBeNull();
  const mark = (number: number) =>
    screen.getByLabelText(`${T.correct}: Вариант ${number}`) as HTMLInputElement;
  fireEvent.click(mark(1));
  fireEvent.click(mark(2)); // only one can be correct
  expect([mark(1).checked, mark(2).checked]).toEqual([false, true]);
  fireEvent.change(screen.getByLabelText(T.type), { target: { value: "MULTIPLE_CHOICE" } });
  fireEvent.click(mark(4));
  click(`${T.up}: Вариант 4`);
  fireEvent.click(screen.getByRole("checkbox", { name: new RegExp(`^${T.partial}`) }));
  fireEvent.change(screen.getByLabelText(T.review), { target: { value: "NEVER" } });

  click(T.save);
  await screen.findByText(new RegExp(T.saved));
  const { content, marking } = requests[0]!.body as {
    content: Survey["content"];
    marking: Survey["marking"];
  };
  const options = content.sections[0]!.questions[0]!.options.map(({ id }) => id);
  expect(marking).toEqual({
    correct: [options[1], options[2]],
    partial_credit: true,
    review: "NEVER",
  });
  expect(JSON.stringify(content)).not.toContain("correct");
});
