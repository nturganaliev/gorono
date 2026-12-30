import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { PublicLinkForm } from "@/components/assignment/public-link-form";
import { newQuestion, newSection, type Survey } from "@/lib/survey";
import ru from "../../../messages/ru.json";
import { PublicSurvey } from "./public-survey";

const question = { ...newQuestion(), id: "q1", text: { ru: "Как дела?", ky: "" } };
const survey = {
  content: {
    languages: ["ru"],
    title: { ru: "Опрос", ky: "" },
    description: { ru: "", ky: "" },
    sections: [{ ...newSection(), questions: [question] }],
  },
  anonymity_mode: "IDENTIFIED",
  due_at: null,
  seconds_left: null,
  grace_seconds: 300,
  once: true,
};
let calls: { method: string; url: string; body: Record<string, unknown> }[];

function backend(status: number, body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: { method: string; body?: string }) => {
      calls.push({ method: init.method, url, body: init.body ? JSON.parse(init.body) : {} });
      return init.method === "POST"
        ? new Response(null, { status: 204 })
        : Response.json(body, { status });
    }),
  );
}

const show = () =>
  render(
    <NextIntlClientProvider locale="ru" messages={ru} timeZone="Asia/Bishkek">
      <PublicSurvey code="abc" />
    </NextIntlClientProvider>,
  );

beforeEach(() => {
  calls = [];
  localStorage.clear();
  sessionStorage.clear();
  vi.stubGlobal("scrollTo", () => {});
});
afterEach(cleanup);

test("a named survey asks who answers first, and one device answers once", async () => {
  backend(200, survey);
  show();
  const name = (await screen.findByLabelText(ru.Public.fullName)) as HTMLInputElement;
  expect(screen.queryByText("Как дела?")).toBeNull();
  fireEvent.change(name, { target: { value: "Анна" } });
  expect(name.checkValidity()).toBe(false); // a surname is missing
  fireEvent.change(name, { target: { value: "Иванова Анна" } });
  expect(name.checkValidity()).toBe(true);
  fireEvent.click(screen.getByText(ru.Public.begin));
  fireEvent.change(screen.getByLabelText(/Как дела/), { target: { value: "Хорошо" } });
  fireEvent.click(screen.getByText(ru.My.submit));
  await screen.findByText(ru.My.thanks);
  const sent = calls.find(({ method }) => method === "POST")!;
  expect(sent.url).toMatch(/\/public\/surveys\/abc\/submit$/);
  expect(sent.body).toMatchObject({ full_name: "Иванова Анна", answers: { q1: "Хорошо" } });
  // The same visit as when the questions were asked for: it gives the order of the options.
  expect(calls[0]!.url).toContain(`visit=${sent.body.visit}`);
  // Nothing about the answer stays on the device.
  expect(JSON.stringify({ ...localStorage, ...sessionStorage })).not.toMatch(/Иванова|Хорошо/);

  cleanup();
  show();
  await screen.findByText(ru.Public.already);
});

test("an anonymous survey asks for no name and may be answered again if allowed", async () => {
  backend(200, { ...survey, anonymity_mode: "ANONYMOUS", once: false });
  show();
  await screen.findByText(/Как дела/);
  expect(screen.queryByLabelText(ru.Public.fullName)).toBeNull();
  screen.getByText(ru.Public.anonymous);
  fireEvent.click(screen.getByText(ru.My.submit));
  fireEvent.click(await screen.findByText(ru.My.answerAgain));
  await screen.findByText(/Как дела/);
  const visits = calls.flatMap(({ method, url }) => (method === "GET" ? [url] : []));
  expect(new Set(visits).size).toBe(2);
  expect(calls.find(({ method }) => method === "POST")!.body.full_name).toBeNull();
});

test("a link that does not work says why", async () => {
  const cases = [
    ["link_not_found", 404, ru.Public.link_not_found],
    ["assignment_ended", 409, ru.Public.assignment_ended],
    ["link_full", 409, ru.Public.link_full],
    ["validation_error", 422, ru.Public.link_not_found], // a mangled address
  ] as const;
  for (const [code, status, text] of cases) {
    backend(status, { code });
    show();
    await screen.findByText(text);
    cleanup();
  }
  backend(409, {
    code: "assignment_not_started",
    details: { opens_at: "2027-01-02T03:30:00+00:00" },
  });
  show();
  await screen.findByText(/02\.01\.2027, 09:30/);
});

test("an administrator makes a link with an end and a limit", async () => {
  backend(200, {});
  const item = { id: "v", versions: [{ anonymity_mode: "ANONYMOUS" }] } as unknown as Survey;
  const onCreated = vi.fn();
  render(
    <NextIntlClientProvider locale="ru" messages={ru} timeZone="Asia/Bishkek">
      <PublicLinkForm survey={item} onCreated={onCreated} />
    </NextIntlClientProvider>,
  );
  screen.getByText(new RegExp(ru.Assign.publicAnonymous));
  fireEvent.change(screen.getByLabelText(`${ru.Assign.due}: ${ru.Assign.date}`), {
    target: { value: "2095-02-01" },
  });
  fireEvent.change(screen.getByLabelText(ru.Assign.limit), { target: { value: "200" } });
  fireEvent.click(screen.getByText(ru.Assign.createLink));
  await vi.waitFor(() => expect(onCreated).toHaveBeenCalled());
  expect(calls[0]!.body).toMatchObject({
    survey_id: "v",
    due_at: "2095-02-01T23:59:00+06:00",
    once: true,
    response_limit: 200,
  });
});
