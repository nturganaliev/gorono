import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";
import ru from "../../../messages/ru.json";
import { NotificationsLink } from "../notifications-link";
import NotificationsPage from "@/app/[locale]/notifications/page";
import { RemindButton } from "./remind-button";

const nav = vi.hoisted(() => ({ path: "/" }));
vi.mock("@/i18n/navigation", () => ({ Link: "a", usePathname: () => nav.path }));
vi.mock("@/components/auth-provider", () => ({ useSignedInUser: () => ({}) }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function show(page: ReactNode, answers: Record<string, unknown>) {
  const requests: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, { method }: { method: string }) => {
      const request = `${method} ${url.replace(/^.*\/api\/v1/, "")}`;
      requests.push(request);
      return Response.json(answers[request] ?? null);
    }),
  );
  render(
    <NextIntlClientProvider locale="ru" messages={ru} timeZone="Asia/Bishkek">
      {page}
    </NextIntlClientProvider>,
  );
  return requests;
}

test("the unread count shows everywhere but on the list itself", async () => {
  nav.path = "/";
  show(<NotificationsLink isAdmin={false} />, { "GET /notifications/unread": 3 });
  await screen.findByLabelText("Уведомления, непрочитанных: 3");
  cleanup();
  nav.path = "/notifications";
  const requests = show(<NotificationsLink isAdmin={false} />, { "GET /notifications/unread": 3 });
  await vi.waitFor(() => expect(requests).toHaveLength(1));
  expect(screen.queryByText("3")).toBeNull();
});

test("opening the list marks new notifications as read", async () => {
  const notice = {
    id: "n",
    type: "SURVEY_REMINDER",
    assignment_id: "a",
    title: { ru: "", ky: "Сурамжылоо" },
    created_at: "2026-12-28T03:00:00Z",
    is_read: false,
  };
  const requests = show(<NotificationsPage />, { "GET /notifications": [notice] });
  const link = await screen.findByText("Вы ещё не ответили на опрос «Сурамжылоо»");
  expect(link.getAttribute("href")).toBe("/assignments/a");
  await vi.waitFor(() => expect(requests).toContain("POST /notifications/read"));
  screen.getByText(/новое/);
});

test("reminding says how many people were reached", async () => {
  show(<RemindButton path="/school/assignments/a" />, {
    "POST /school/assignments/a/remind": { reminded: 21 },
  });
  fireEvent.click(screen.getByRole("button", { name: ru.School.remind }));
  await screen.findByText("Напоминание отправлено 21 человеку.");
});
