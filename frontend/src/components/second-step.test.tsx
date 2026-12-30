import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";
import { EntryGate } from "@/components/change-password";
import ru from "../../messages/ru.json";
import LoginPage from "@/app/[locale]/login/page";
import AdminLayout from "@/app/[locale]/admin/layout";
import { AuthProvider } from "@/components/auth-provider";
import type { User } from "@/lib/types";

const push = vi.hoisted(() => vi.fn());
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
  useRouter: () => ({ push, replace: push }),
  usePathname: () => "/",
}));

vi.mock("next/navigation", () => ({ useSearchParams: () => new URLSearchParams() }));

const admin = (mfa_enabled: boolean): User => ({
  id: "a",
  email: "a@example.org",
  last_name: "А",
  first_name: "Б",
  middle_name: "",
  status: "ACTIVE",
  preferred_locale: "ru",
  mfa_enabled,
  needs_second_step: !mfa_enabled,
  second_step_locked: true,
  second_step_on: false,
  is_invited: false,
  can_be_deleted: false,
  is_first_admin: false,
  must_change_password: false,
  membership: { role: "GORONO_ADMIN", school: null, can_view_answers: true },
});
const session = (enabled: boolean) => ({ access_token: "t", user: admin(enabled) });

function show(page: ReactNode, answer: (path: string, body: Record<string, string>) => Response) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: { body?: string }) =>
      answer(url.replace(/^.*\/api\/v1/, ""), init.body ? JSON.parse(init.body) : {}),
    ),
  );
  render(
    <NextIntlClientProvider locale="ru" messages={ru} timeZone="Asia/Bishkek">
      <AuthProvider>{page}</AuthProvider>
    </NextIntlClientProvider>,
  );
}
const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });
const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("login asks for the code only when it is needed, and keeps the password", async () => {
  const bodies: Record<string, string>[] = [];
  show(<LoginPage />, (path, body) => {
    if (path !== "/auth/login") return Response.json({ code: "unauthorized" }, { status: 401 });
    bodies.push(body);
    return body.code
      ? Response.json(session(true))
      : Response.json({ code: "second_step_required" }, { status: 401 });
  });
  type(ru.Fields.email, "a@example.org");
  type(ru.Fields.password, "secret");
  expect(screen.queryByLabelText(ru.SecondStep.code)).toBeNull();
  click(ru.Login.submit);
  await screen.findByLabelText(ru.SecondStep.code);
  expect(screen.queryByRole("alert")).toBeNull();
  type(ru.SecondStep.code, "123456");
  click(ru.Login.submit);
  await vi.waitFor(() => expect(push).toHaveBeenCalledWith("/"));
  expect(bodies).toEqual([
    { email: "a@example.org", password: "secret" },
    { email: "a@example.org", password: "secret", code: "123456" },
  ]);
});

test("an administrator sets up the app, sees the recovery codes, and only then goes on", async () => {
  const page = (
    <EntryGate>
      <AdminLayout params={Promise.resolve({ locale: "ru" })}>SECRET PAGE</AdminLayout>
    </EntryGate>
  );
  show(page, (path) =>
    Response.json(
      path === "/auth/refresh"
        ? session(false)
        : path === "/auth/second-step/setup"
          ? { secret: "ABCDEFGH", image: "data:image/svg+xml,x" }
          : { ...session(true), recovery_codes: ["AAAA-BBBB-CCCC"] },
    ),
  );
  await screen.findByText(ru.SecondStep.why);
  expect(screen.queryByText("SECRET PAGE")).toBeNull();
  click(ru.SecondStep.start);
  await screen.findByAltText(ru.SecondStep.qr);
  screen.getByText("ABCD EFGH");
  type(ru.SecondStep.code, "123456");
  click(ru.SecondStep.confirm);
  await screen.findByText("AAAA-BBBB-CCCC");
  expect(screen.queryByText("SECRET PAGE")).toBeNull();
  click(ru.SecondStep.saved);
  await screen.findByText("SECRET PAGE");
});
