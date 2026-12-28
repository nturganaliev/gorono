import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import ru from "../../messages/ru.json";
import LoginPage from "./[locale]/login/page";
import RegisterPage from "./[locale]/register/page";
import AccountPage from "./[locale]/account/page";
import SchoolsPage from "./[locale]/admin/schools/page";
import SurveysPage from "./[locale]/admin/surveys/page";
import ImportPage from "./[locale]/admin/users/import/page";
import UsersPage from "./[locale]/admin/users/page";
import HomePage from "./[locale]/page";
import { AuthProvider } from "@/components/auth-provider";
import type { User, UserStatus } from "@/lib/types";

const push = vi.hoisted(() => vi.fn());
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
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
    preferred_locale: "ru",
    status,
    mfa_enabled: false,
    is_invited: false,
    can_be_deleted: false,
    membership: { role: "TEACHER", school: SCHOOL, can_view_answers: false },
  };
}

type Answer = [status: number, body: unknown];
let requests: { method: string; path: string; body: unknown }[];

function backend(routes: Record<string, Answer>) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: { method: string; body?: string | Blob }) => {
      const path = url.replace(/^.*\/api\/v1/, "");
      requests.push({
        method: init.method,
        path,
        body: typeof init.body === "string" ? JSON.parse(init.body) : init.body,
      });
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
    "GET /admin/users": [200, { items: people, total: 1, page: 1 }],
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
    "GET /admin/users": [200, { items: [added], total: 1, page: 1 }],
    "GET /admin/schools": [200, [{ ...SCHOOL, code: "1", address: "", is_active: true }]],
    "POST /admin/users": [201, added],
    "POST /admin/users/new/invite": [200, added],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<UsersPage />);
  fireEvent.click(screen.getByRole("button", { name: ru.Users.add }));
  // The filters behind the dialog have a role and a school too.
  const dialog = within(document.querySelector("dialog")!);
  const role = await dialog.findByLabelText(ru.Fields.role);
  expect(within(role).queryByText(ru.Roles.GORONO_ADMIN)).toBeNull();
  type(ru.Fields.lastName, "Асанов");
  type(ru.Fields.firstName, "Бакыт");
  type(ru.Fields.email, "new@example.org");
  fireEvent.change(dialog.getByLabelText(ru.Fields.school), { target: { value: "s1" } });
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

test("an administrator sends a link for a new password", async () => {
  const user = person("active", "ACTIVE");
  backend({
    "GET /admin/users": [200, { items: [user], total: 1, page: 1 }],
    "POST /admin/users/active/password-reset": [200, user],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<UsersPage />);
  fireEvent.click(await screen.findByRole("button", { name: /^Сбросить пароль: active/ }));
  await screen.findByText(ru.Users.resetPasswordQuestion);
  expect(requests.some((r) => r.method === "POST" && r.path.includes("password"))).toBe(false);
  fireEvent.click(screen.getByText(ru.Users.resetPassword, { selector: "[type=submit]" }));
  await screen.findByText(/active@example.org/, { selector: "[role=status]" });
  expect(requests.some((r) => r.path === "/admin/users/active/password-reset")).toBe(true);
});

const sent = (path: string) => requests.find((r) => r.path === path)?.body;
const session = (user: User): Answer => [200, { access_token: "t", user }];

test("name, email, role and school are changed in one place", async () => {
  const user = person("active", "ACTIVE");
  backend({
    "GET /admin/users": [200, { items: [user], total: 1, page: 1 }],
    "GET /admin/schools": [200, [{ ...SCHOOL, code: "1", address: "", is_active: true }]],
    "PUT /admin/users/active/membership": [200, user],
    "PUT /admin/users/active/details": [200, { ...user, email: "right@example.org" }],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<UsersPage />);
  fireEvent.click(await screen.findByRole("button", { name: /^Изменить: active/ }));
  const dialog = within(document.querySelector("dialog")!);
  const role = await dialog.findByLabelText(ru.Fields.role);
  fireEvent.change(role, { target: { value: "SCHOOL_DEPUTY" } });
  type(ru.Fields.email, "right@example.org");
  fireEvent.click(screen.getByText(ru.Common.save));
  await screen.findByText(/right@example.org/, { selector: "[role=status]" });
  expect(sent("/admin/users/active/details")).toEqual({
    last_name: "active",
    first_name: "Имя",
    middle_name: "",
    email: "right@example.org",
  });
  expect(sent("/admin/users/active/membership")).toEqual({
    role: "SCHOOL_DEPUTY",
    school_id: "s1",
  });
});

test("a list from Excel is shown before anyone is invited", async () => {
  const good = { email: "a@example.org" };
  const row = {
    number: 2,
    name: "Асанова Айгүл",
    role: "Завуч",
    school: "1",
    email: "a@example.org",
  };
  backend({
    "POST /admin/users/import/check": [
      200,
      [
        { ...row, problems: [], person: good },
        { ...row, number: 3, problems: ["school"], person: null },
      ],
    ],
    "POST /admin/users/import": [201, { invited: 1 }],
  });
  show(<ImportPage />);
  const file = new File(["x"], "staff.xlsx");
  fireEvent.change(screen.getByLabelText(ru.Import.choose), { target: { files: [file] } });
  await screen.findByText(ru.Import.problem.school);
  expect(sent("/admin/users/import")).toBeUndefined();
  fireEvent.click(screen.getByRole("button", { name: "Пригласить 1 человека" }));
  await screen.findByText("Приглашение отправлено 1 человеку.");
  expect(sent("/admin/users/import")).toEqual({ people: [good] });
});

test("a person changes their own password", async () => {
  const user = person("a", "ACTIVE");
  backend({ "POST /auth/refresh": session(user), "POST /auth/password/change": session(user) });
  show(<AccountPage />);
  await screen.findByText("a@example.org");
  type(ru.Account.current, "old password");
  type(ru.Fields.newPassword, "a brand new password");
  fireEvent.click(screen.getByRole("button", { name: ru.Account.changePassword }));
  await screen.findByText(ru.Account.passwordChanged);
  expect(sent("/auth/password/change")).toEqual({
    current_password: "old password",
    password: "a brand new password",
  });
  expect(screen.getByLabelText<HTMLInputElement>(ru.Account.current).value).toBe("");
});

test("an administrator starts with the overview", async () => {
  const admin = person("boss", "ACTIVE");
  admin.membership = { role: "GORONO_ADMIN", school: null, can_view_answers: false };
  admin.mfa_enabled = true;
  backend({
    "POST /auth/refresh": session(admin),
    "GET /admin/overview": [
      200,
      {
        active_schools: 1,
        staff: 4,
        waiting: 2,
        invited: 0,
        surveys: [
          {
            id: "as1",
            survey_id: "su1",
            title: { ru: "Весна", ky: "" },
            due_at: null,
            recipients: 4,
            submitted: 1,
          },
        ],
        schools: [{ school: SCHOOL, recipients: 4, submitted: 1 }],
      },
    ],
  });
  show(<HomePage />);
  await screen.findByText(ru.Overview.openWaiting);
  const answered = screen.getByText(ru.Overview.answered).nextElementSibling;
  expect(answered?.textContent).toBe("25%");
  const link = screen.getByRole("link", { name: "Весна" });
  expect(link.getAttribute("href")).toBe("/admin/surveys/su1/assignments/as1");
  const school = screen.getByText("Школа 1").closest("li")!;
  expect(school.textContent).toContain("1 из 4 · 25%");
  expect(school.querySelector<HTMLElement>(".bar")!.style.width).toBe("25%");
});

test("a survey is copied under a new code", async () => {
  const survey = {
    id: "su1",
    code: "spring",
    kind: "PERIODIC",
    anonymity_mode: "IDENTIFIED",
    status: "DRAFT",
    title: { ru: "Весна", ky: "" },
    versions: [],
  };
  backend({
    "GET /admin/surveys": [200, [survey]],
    "POST /admin/surveys/su1/copy": [201, { ...survey, id: "su2" }],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<SurveysPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Скопировать: spring" }));
  type(ru.Surveys.newCode, "autumn");
  fireEvent.click(screen.getByText(ru.Surveys.copy, { selector: "[type=submit]" }));
  await vi.waitFor(() => expect(push).toHaveBeenCalledWith("/admin/surveys/su2"));
  expect(sent("/admin/surveys/su1/copy")).toEqual({ code: "autumn" });
});

test("a draft is deleted only after a confirmation, a published survey never", async () => {
  const survey = {
    id: "su1",
    code: "draft",
    kind: "PERIODIC",
    anonymity_mode: "IDENTIFIED",
    status: "DRAFT",
    title: { ru: "Черновик", ky: "" },
    versions: [],
  };
  const published = { ...survey, id: "su2", code: "live", versions: [{ version_number: 1 }] };
  backend({
    "GET /admin/surveys": [200, [survey, published]],
    "DELETE /admin/surveys/su1": [200, null],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<SurveysPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Удалить: draft" }));
  expect(screen.queryByRole("button", { name: "Удалить: live" })).toBeNull();
  expect(requests.some((r) => r.method === "DELETE")).toBe(false);
  fireEvent.click(screen.getByText(ru.Surveys.delete, { selector: "[type=submit]" }));
  await vi.waitFor(() =>
    expect(requests.find((r) => r.method === "DELETE")?.path).toBe("/admin/surveys/su1"),
  );
});

test("a long list is shown in pages, the size of a page is remembered, an unused school goes", async () => {
  const schools = Array.from({ length: 25 }, (_, index) => ({
    id: `s${index + 1}`,
    code: `c${index + 1}`,
    name_ru: `Школа ${index + 1}`,
    name_ky: "",
    address: "",
    is_active: true,
    can_be_deleted: index === 0,
  }));
  backend({ "GET /admin/schools": [200, schools], "DELETE /admin/schools/s1": [200, null] });
  show(<SchoolsPage />);
  await screen.findByText("Школа 20");
  expect(screen.queryByText("Школа 21")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Страница 2" }));
  expect(screen.getByText("Школа 21")).toBeDefined();
  expect(screen.getByText("21–25 из 25")).toBeDefined();
  fireEvent.change(screen.getByLabelText(ru.Pages.perPage), { target: { value: "50" } });
  expect(screen.getByText("Школа 1")).toBeDefined();
  expect(screen.getByText("Школа 25")).toBeDefined();
  expect(localStorage.getItem("page-size")).toBe("50");

  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  expect(screen.getAllByRole("button", { name: /^Удалить/ })).toHaveLength(1);
  fireEvent.click(screen.getByRole("button", { name: "Удалить: Школа 1" }));
  expect(requests.some((r) => r.method === "DELETE")).toBe(false);
  fireEvent.click(screen.getByText(ru.Schools.delete, { selector: "[type=submit]" }));
  await vi.waitFor(() =>
    expect(requests.find((r) => r.method === "DELETE")?.path).toBe("/admin/schools/s1"),
  );
});

test("only an account nobody entered can be deleted, after a confirmation", async () => {
  const invited = { ...person("new", "ACTIVE"), is_invited: true, can_be_deleted: true };
  backend({
    "GET /admin/users": [200, { items: [invited, person("active", "ACTIVE")], total: 2, page: 1 }],
    "DELETE /admin/users/new": [200, null],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<UsersPage />);
  fireEvent.click(await screen.findByRole("button", { name: /^Удалить: new/ }));
  expect(screen.queryByRole("button", { name: /^Удалить: active/ })).toBeNull();
  expect(requests.some((r) => r.method === "DELETE")).toBe(false);
  fireEvent.click(screen.getByText(ru.Users.delete, { selector: "[type=submit]" }));
  await vi.waitFor(() =>
    expect(requests.find((r) => r.method === "DELETE")?.path).toBe("/admin/users/new"),
  );
});
