import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";
import ky from "../../../messages/ky.json";
import ru from "../../../messages/ru.json";
import AreasPage from "@/app/[locale]/admin/areas/page";
import { Toasts } from "@/components/toasts";
import { shade, type Areas, type Today as TodayData } from "@/lib/dashboards";
import { Today } from "./today";

vi.mock("@/i18n/navigation", () => ({ Link: "a" }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function show(page: ReactNode, answers: Record<string, unknown>, locale: "ru" | "ky" = "ru") {
  const requests: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, { method }: { method: string }) => {
      const request = `${method} ${url.replace(/^.*\/api\/v1/, "")}`;
      requests.push(request);
      return Response.json(answers[request] ?? []);
    }),
  );
  render(
    <NextIntlClientProvider
      locale={locale}
      messages={locale === "ru" ? ru : ky}
      timeZone="Asia/Bishkek"
    >
      {page}
      <Toasts />
    </NextIntlClientProvider>,
  );
  return requests;
}

const survey = (id: string) => ({
  id,
  survey_id: `s-${id}`,
  title: { ru: `Опрос ${id}`, ky: "" },
  status: "ACTIVE" as const,
  opens_at: "2026-12-01T03:00:00Z",
  due_at: "2026-12-07T17:59:59Z",
});
const school = (id: string) => ({
  id,
  name_ru: `Школа ${id}`,
  name_ky: `Мектеп ${id}`,
  place_id: null,
});

const today: TodayData = {
  surveys: [survey("a"), survey("b")],
  survey: survey("a"),
  recipients: 40,
  submitted: 20,
  days_running: 3,
  days_left: 3,
  days: [
    { day: "2026-12-01", total: 5 },
    { day: "2026-12-02", total: 9 },
    { day: "2026-12-03", total: 14 },
    { day: "2026-12-04", total: 20 },
  ],
  today: 6,
  yesterday: 5,
  forecast: 34,
  waiting: 1,
  waiting_days: 3,
  attention: [
    { kind: "SILENT_SCHOOLS", urgent: true, count: 2, schools: [school("1"), school("2")] },
    { kind: "NOT_ENTERED", urgent: false, count: 23, schools: [] },
  ],
};

const tile = (label: string) => screen.getByText(label, { selector: "dt" }).parentElement!;

test("the first page says how it goes, where it leads and what to do", async () => {
  const remind = "POST /admin/assignments/a/remind?silent_schools=true";
  const requests = show(<Today />, { "GET /admin/today": today, [remind]: { reminded: 7 } });
  await screen.findByText("При таком темпе к сроку ответят примерно 85%.");
  expect(tile(ru.Today.answered).textContent).toContain("50%20 из 40");
  expect(tile(ru.Today.today).textContent).toContain("+6Вчера: +5");
  expect(tile(ru.Today.left).textContent).toContain("3 дняСрок: 07.12.2026");
  screen.getByText("будет ≈34");
  screen.getByText("2 школы без единого ответа");
  screen.getByText("Школа 1, Школа 2");
  const entered = screen.getByText(ru.Today.NOT_ENTERED.action);
  expect(entered.getAttribute("href")).toBe("/admin/users?status=INVITED");
  fireEvent.click(screen.getByRole("button", { name: ru.Today.SILENT_SCHOOLS.action }));
  await screen.findByText("Напоминание отправлено 7 людям.");
  expect(requests).toContain(remind);
});

test("another survey is loaded when it is chosen", async () => {
  const requests = show(<Today />, { "GET /admin/today": today });
  fireEvent.change(await screen.findByLabelText(ru.Results.survey), { target: { value: "b" } });
  await vi.waitFor(() => expect(requests).toContain("GET /admin/today?assignment_id=b"));
});

test("an anonymous survey has no picture by days, and says why", async () => {
  const data = { ...today, days: [], today: null, yesterday: null, forecast: null };
  show(<Today />, { "GET /admin/today": data }, "ky");
  await screen.findByText(ky.Today.anonymous);
  expect(screen.queryByRole("img")).toBeNull();
  expect(tile(ky.Today.today).textContent).toContain(`—${ky.Today.noTime}`);
});

const place = (id: string) => ({ id, parent_id: "o", name_ru: `Район ${id}`, name_ky: "" });
const cell = (role: "TEACHER" | "SCHOOL_DEPUTY", submitted: number, recipients: number) => ({
  role,
  submitted,
  recipients,
});
const areas: Areas = {
  surveys: [survey("a")],
  survey: survey("a"),
  recipients: 40,
  submitted: 25,
  roles: ["SCHOOL_DEPUTY", "TEACHER"],
  areas: [
    {
      place: place("x"),
      recipients: 10,
      submitted: 10,
      roles: [cell("SCHOOL_DEPUTY", 1, 1), cell("TEACHER", 9, 9)],
    },
    { place: place("y"), recipients: 30, submitted: 15, roles: [cell("TEACHER", 15, 30)] },
  ],
  schools: [
    { school: school("3"), area_id: "y", recipients: 10, submitted: 0, week: 0, pace: "STUCK" },
    { school: school("2"), area_id: "y", recipients: 20, submitted: 15, week: 4, pace: "SLOW" },
    { school: school("1"), area_id: "x", recipients: 10, submitted: 10, week: 2, pace: null },
  ],
};

test("districts, positions and schools are compared, and a district opens its schools", async () => {
  show(<AreasPage />, { "GET /admin/areas": areas });
  const card = (name: string) => screen.getByText(name, { selector: "h2" }).closest("section")!;
  await screen.findByText(ru.Areas.byArea);
  screen.getByText("Вся область: 63%, 25 из 40");
  const cells = within(card(ru.Areas.byRole)).getAllByRole("cell");
  expect(cells.map((one) => [one.textContent, one.dataset.shade])).toEqual([
    ["100%", "4"],
    ["100%", "4"],
    ["—", undefined],
    ["50%", "2"],
  ]);
  const behind = within(card(ru.Areas.behind)).getAllByRole("row").slice(1);
  expect(behind.map((row) => row.textContent)).toEqual([
    "Школа 30 из 10+0 Нет движения",
    "Школа 215 из 20+4 Медленно",
  ]);
  expect(within(card(ru.Areas.best)).getAllByRole("row")[1]!.textContent).toBe(
    "Школа 1Район x10 из 10",
  );
  fireEvent.click(screen.getByRole("button", { name: "Район x" }));
  screen.getByText("Район x: 100%, 10 из 10");
  screen.getByText(ru.Areas.nobodyBehind);
  expect(card("Район x").querySelectorAll("li")).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: ru.Areas.back }));
  screen.getByText(ru.Areas.byArea);
});

test("shades go by twenty percent", () => {
  expect([0, 19, 20, 80, 100].map((part) => shade(part, 100))).toEqual([0, 0, 1, 4, 4]);
  expect(shade(0, 0)).toBeNull();
});
