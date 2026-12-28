import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import ru from "../../messages/ru.json";
import LoginPage from "./[locale]/login/page";
import RegisterPage from "./[locale]/register/page";
import UsersPage from "./[locale]/admin/users/page";
import { AuthProvider } from "@/components/auth-provider";
import type { User, UserStatus } from "@/lib/types";

const push = vi.hoisted(() => vi.fn());
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children }: { href: string; children: ReactNode }) => <a href={href}>{children}</a>,
  useRouter: () => ({ push, replace: push }),
  usePathname: () => "/",
}));

const SCHOOL = { id: "s1", name_ru: "Школа 1", name_ky: "Мектеп 1" };

function person(id: string, status: UserStatus): User {
  return {
    id,
    email: `${id}@example.org`,
    last_name: id,
    first_name: "Имя",
    middle_name: "",
    status,
    mfa_enabled: false,
    is_invited: false,
    membership: { role: "TEACHER", school: SCHOOL, can_view_answers: false },
  };
}

type Answer = [status: number, body: unknown];
let requests: { method: string; path: string; body: unknown }[];

function backend(routes: Record<string, Answer>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: { method: string; body?: string }) => {
      const path = url.replace(/^.*\/api\/v1/, "");
      requests.push({ method: init.method, path, body: init.body && JSON.parse(init.body) });
      const [status, body] = routes[`${init.method} ${path.split("?")[0]}`] ?? [
        401,
        { code: "unauthorized" },
      ];
      return Response.json(body, { status });
    }),
  );
}

function show(page: ReactNode) {
  render(
    <NextIntlClientProvider locale="ru" messages={ru} timeZone="Asia/Bishkek">
      <AuthProvider>{page}</AuthProvider>
    </NextIntlClientProvider>,
  );
}

const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

beforeEach(() => {
  requests = [];
  push.mockClear();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("login shows a translated error, then signs in", async () => {
  backend({ "POST /auth/login": [401, { code: "invalid_credentials" }] });
  show(<LoginPage />);
  type(ru.Fields.email, "a@example.org");
  type(ru.Fields.password, "secret");
  fireEvent.click(screen.getByRole("button", { name: ru.Login.submit }));
  expect((await screen.findByRole("alert")).textContent).toBe(ru.Errors.invalid_credentials);

  backend({ "POST /auth/login": [200, { access_token: "t", user: person("a", "ACTIVE") }] });
  fireEvent.click(screen.getByRole("button", { name: ru.Login.submit }));
  await vi.waitFor(() => expect(push).toHaveBeenCalledWith("/"));
});

test("login with an unverified email offers to resend the message", async () => {
  backend({
    "POST /auth/login": [403, { code: "email_unverified" }],
    "POST /auth/resend-verification": [202, { status: "accepted" }],
  });
  show(<LoginPage />);
  type(ru.Fields.email, "a@example.org");
  type(ru.Fields.password, "secret");
  fireEvent.click(screen.getByRole("button", { name: ru.Login.submit }));
  fireEvent.click(await screen.findByRole("button", { name: ru.CheckMail.resend }));
  await screen.findByText(ru.CheckMail.resent);
});

test("registration never offers the administrator role", async () => {
  backend({
    "GET /schools": [200, [SCHOOL]],
    "POST /auth/register": [202, { status: "accepted" }],
  });
  show(<RegisterPage />);
  const role = await screen.findByLabelText(ru.Fields.role);
  expect(within(role).queryByText(ru.Roles.GORONO_ADMIN)).toBeNull();
  fireEvent.change(role, { target: { value: "TEACHER" } });
  type(ru.Fields.school, "s1");
  type(ru.Fields.lastName, "Асанов");
  type(ru.Fields.firstName, "Бакыт");
  type(ru.Fields.password, "long enough password");
  type(ru.Fields.email, "a@example.org");
  fireEvent.click(screen.getByRole("button", { name: ru.Register.submit }));
  await screen.findByRole("heading", { name: ru.CheckMail.title });
  expect(requests.at(-1)?.body).toMatchObject({ role: "TEACHER", school_id: "s1", locale: "ru" });
});

test("a development centre specialist registers without a school", async () => {
  backend({ "GET /schools": [200, [SCHOOL]] });
  show(<RegisterPage />);
  const role = await screen.findByLabelText(ru.Fields.role);
  screen.getByLabelText(ru.Fields.school);
  fireEvent.change(role, { target: { value: "DEVELOPMENT_SPECIALIST" } });
  expect(screen.queryByLabelText(ru.Fields.school)).toBeNull();
});

test("each account offers only the actions its status allows", async () => {
  const people = [
    person("pending", "PENDING_APPROVAL"),
    person("unverified", "EMAIL_UNVERIFIED"),
    person("active", "ACTIVE"),
  ];
  backend({
    "GET /admin/users": [200, { items: people, next_cursor: null }],
    "POST /admin/users/pending/approve": [200, people[0]],
  });
  show(<UsersPage />);
  const approve = await screen.findByRole("button", { name: /^Одобрить: pending/ });
  expect(screen.queryByRole("button", { name: /unverified/ })).toBeNull();
  expect(screen.queryByRole("button", { name: /^Одобрить: active/ })).toBeNull();
  screen.getByRole("button", { name: /^Заблокировать: active/ });
  fireEvent.click(approve);
  await vi.waitFor(() =>
    expect(requests.some((r) => r.path === "/admin/users/pending/approve")).toBe(true),
  );
});

test("an administrator adds a person, who gets an invitation", async () => {
  const added = { ...person("new", "ACTIVE"), is_invited: true };
  backend({
    "GET /admin/users": [200, { items: [added], next_cursor: null }],
    "GET /admin/schools": [200, [{ ...SCHOOL, code: "1", address: "", is_active: true }]],
    "POST /admin/users": [201, added],
    "POST /admin/users/new/invite": [200, added],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<UsersPage />);
  fireEvent.click(screen.getByRole("button", { name: ru.Users.add }));
  const role = await screen.findByLabelText(ru.Fields.role);
  expect(within(role).queryByText(ru.Roles.GORONO_ADMIN)).toBeNull();
  type(ru.Fields.lastName, "Асанов");
  type(ru.Fields.firstName, "Бакыт");
  type(ru.Fields.email, "new@example.org");
  type(ru.Fields.school, "s1");
  fireEvent.click(screen.getByText(ru.Users.sendInvitation));
  await screen.findByText(/new@example.org.*отправлено|отправлено.*new@example.org/);
  expect(requests.find((r) => r.method === "POST" && r.path === "/admin/users")?.body).toEqual({
    last_name: "Асанов",
    first_name: "Бакыт",
    middle_name: "",
    email: "new@example.org",
    role: "TEACHER",
    school_id: "s1",
    locale: "ru",
  });
  await screen.findByText(ru.Users.invited);
  fireEvent.click(screen.getByRole("button", { name: /^Отправить приглашение ещё раз: new/ }));
  await vi.waitFor(() =>
    expect(requests.some((r) => r.path === "/admin/users/new/invite")).toBe(true),
  );
});
