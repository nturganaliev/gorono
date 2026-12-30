import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { NextIntlClientProvider } from "next-intl";
import type { ReactNode } from "react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { SiteHeader } from "@/components/site-header";
import { clearToast, Toasts } from "@/components/toasts";
import { InviteDialog } from "@/components/users/dialogs";
import ru from "../../messages/ru.json";
import LoginPage from "./[locale]/login/page";
import RegisterPage from "./[locale]/register/page";
import AccountPage from "./[locale]/account/page";
import SchoolsPage from "./[locale]/admin/schools/page";
import SurveysPage from "./[locale]/admin/surveys/page";
import ImportPage from "./[locale]/admin/users/import/page";
import UsersPage from "./[locale]/admin/users/page";
import HomePage from "./[locale]/page";
import { AssignForm } from "@/components/assignment/assign-form";
import { AuthProvider, innerPath } from "@/components/auth-provider";
import { EntryGate } from "@/components/change-password";
import SchoolMap from "@/components/school-map";
import MapPage from "./[locale]/map/page";
import TextsPage from "./[locale]/admin/settings/texts/page";
import type { Survey } from "@/lib/survey";
import type { User, UserStatus } from "@/lib/types";

const push = vi.hoisted(() => vi.fn());
const refresh = vi.hoisted(() => vi.fn());
vi.mock("@/i18n/navigation", () => ({
  Link: ({ href, children }: { href: string; children: ReactNode }) => (
    <a href={href}>{children}</a>
  ),
  useRouter: () => ({ push, replace: push, refresh }),
  usePathname: () => "/",
}));

const address = vi.hoisted(() => ({ search: "" }));
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(address.search),
}));

const SCHOOL = { id: "s1", name_ru: "Школа 1", name_ky: "Мектеп 1", place_id: null };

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
    is_first_admin: false,
    second_step_on: false,
    must_change_password: false,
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
      <AuthProvider>
        {page}
        <Toasts />
      </AuthProvider>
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
  clearToast();
  cleanup();
  vi.unstubAllGlobals();
});

test("an error names the fields to correct, or gives a number to report", async () => {
  const details = [{ loc: ["body", "email"], msg: "bad", type: "value_error" }];
  backend({ "POST /auth/login": [422, { code: "validation_error", details }] });
  show(<LoginPage />);
  type(ru.Fields.email, "a@example.org");
  type(ru.Fields.password, "secret");
  fireEvent.click(screen.getByRole("button", { name: ru.Login.submit }));
  const text = ru.Errors.check_fields.replace("{fields}", `«${ru.Fields.email}»`);
  expect((await screen.findByRole("alert")).textContent).toBe(text);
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
  await vi.waitFor(() => expect(push).toHaveBeenCalledWith("/login?after=register"));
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
  address.search = "status=PENDING_APPROVAL";
  show(<UsersPage />);
  const status = () => screen.getByLabelText(ru.Users.status) as HTMLSelectElement;
  expect(status().value).toBe("PENDING_APPROVAL");
  cleanup();
  address.search = "";
  show(<UsersPage />);
  expect(status().value).toBe("");
  const approve = await screen.findByRole("button", { name: /^Одобрить: pending/ });
  // Nobody proved that this address is theirs, so the administrator is asked first.
  HTMLDialogElement.prototype.showModal ??= () => {};
  fireEvent.click(screen.getByRole("button", { name: /^Одобрить: unverified/ }));
  await screen.findByText(ru.Users.approveQuestion);
  expect(requests.some((r) => r.path.endsWith("/approve"))).toBe(false);
  HTMLDialogElement.prototype.close ??= () => {};
  fireEvent.click(screen.getByText(ru.Common.cancel));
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
  // An administrator has no school. The tick is there all the same.
  const role = await dialog.findByLabelText(ru.Fields.role);
  fireEvent.change(role, { target: { value: "GORONO_ADMIN" } });
  dialog.getByText(ru.Users.newAdminNote);
  expect(dialog.queryByLabelText(ru.Fields.school)).toBeNull();
  expect(screen.getByLabelText(ru.Users.changeAtLogin)).toBeDefined();
  fireEvent.change(role, { target: { value: "TEACHER" } });
  type(ru.Fields.lastName, "Асанов");
  type(ru.Fields.firstName, "Бакыт");
  type(ru.Fields.email, "new@example.org");
  fireEvent.change(dialog.getByLabelText(ru.Fields.school), { target: { value: "s1" } });
  fireEvent.click(screen.getByLabelText(ru.Users.sendInvitation));
  fireEvent.click(screen.getByText(ru.Users.sendInvitation, { selector: "button" }));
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
  await screen.findByText(ru.Users.invited, { selector: ".pill" });
  const buttons = screen.getAllByRole("button", { name: /: new/ });
  expect(buttons.map((button) => button.textContent)).toEqual([
    ru.Users.change,
    ru.Users.resetPassword,
    ru.Users.delete,
  ]);
  fireEvent.click(buttons[1]!);
  screen.getByText(ru.Users.temporaryInvited);
  fireEvent.click(screen.getByLabelText(ru.Users.invite));
  fireEvent.click(screen.getByText(ru.Users.sendLink));
  await vi.waitFor(() =>
    expect(requests.some((r) => r.path === "/admin/users/new/invite")).toBe(true),
  );
});

test("a new password is made to pass on, or a link is sent", async () => {
  const user = person("active", "ACTIVE");
  const path = "/admin/users/active";
  backend({
    "GET /admin/users": [200, { items: [user], total: 1, page: 1 }],
    [`POST ${path}/password-reset`]: [200, user],
    [`POST ${path}/temporary-password`]: [200, { password: "abcd-efgh-jkmn" }],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  const writeText = vi.fn(async () => {});
  vi.stubGlobal("navigator", { clipboard: { writeText } });
  show(<UsersPage />);
  const reset = await screen.findByRole("button", { name: /^Сбросить пароль: active/ });
  fireEvent.click(reset);
  const box = screen.getByLabelText(ru.Users.changeAtLogin) as HTMLInputElement;
  expect(box.checked).toBe(true);
  expect(requests.some((r) => r.path.startsWith(`${path}/`))).toBe(false);
  fireEvent.click(screen.getByText(ru.Users.makePassword));
  const message = await screen.findByLabelText(ru.Users.temporaryTitle, { selector: "textarea" });
  expect(sent(`${path}/temporary-password`)).toEqual({ change_at_login: true });
  expect((message as HTMLTextAreaElement).value).toContain("abcd-efgh-jkmn");
  fireEvent.click(screen.getByText(ru.Users.copyMessage));
  await screen.findByText(ru.Users.copied);
  expect(writeText).toHaveBeenCalledWith((message as HTMLTextAreaElement).value);
  fireEvent.click(screen.getByText(ru.Common.close));

  fireEvent.click(reset);
  fireEvent.click(screen.getByLabelText(ru.Users.way_link));
  fireEvent.click(screen.getByText(ru.Users.sendLink));
  await screen.findByText(/active@example.org/, { selector: ".toasts div" });
  expect(requests.some((r) => r.path === `${path}/password-reset`)).toBe(true);
});

test("someone with a temporary password first chooses their own", async () => {
  const user = { ...person("active", "ACTIVE"), must_change_password: true };
  backend({
    "POST /auth/refresh": session(user),
    "POST /auth/password/change": session({ ...user, must_change_password: false }),
  });
  show(
    <EntryGate>
      <p>работа</p>
    </EntryGate>,
  );
  await screen.findByText(ru.Account.ownPassword);
  expect(screen.queryByText("работа")).toBeNull();
  screen.getByText(ru.PasswordRules.length);
  type(ru.Account.current, "abcd-efgh-jkmn");
  type(ru.Fields.newPassword, "my own password");
  fireEvent.click(screen.getByText(ru.Account.changePassword));
  await screen.findByText("работа");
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
  await screen.findByText(/right@example.org/, { selector: ".toasts div" });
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

test("an administrator adds a person with a password at once", async () => {
  backend({
    "GET /admin/users": [200, { items: [], total: 0, page: 1 }],
    "GET /admin/schools": [200, [{ ...SCHOOL, code: "1", address: "", is_active: true }]],
    "POST /admin/users/with-password": [201, { password: "abcde-fghij" }],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  show(<UsersPage />);
  fireEvent.click(screen.getByRole("button", { name: ru.Users.add }));
  await screen.findByLabelText(ru.Fields.lastName);
  type(ru.Fields.lastName, "Асанов");
  type(ru.Fields.firstName, "Бакыт");
  type(ru.Fields.email, "new@example.org");
  const dialog = within(document.querySelector("dialog")!);
  fireEvent.change(dialog.getByLabelText(ru.Fields.school), { target: { value: "s1" } });
  fireEvent.click(screen.getByText(ru.Users.addWithPassword));
  const message = await screen.findByLabelText<HTMLTextAreaElement>(ru.Users.temporaryTitle, {
    selector: "textarea",
  });
  expect(message.value).toContain("abcde-fghij");
  expect(message.value).toContain("new@example.org");
  expect(sent("/admin/users/with-password")).toEqual({
    last_name: "Асанов",
    first_name: "Бакыт",
    middle_name: "",
    email: "new@example.org",
    role: "TEACHER",
    school_id: "s1",
    locale: "ru",
    change_at_login: true,
  });
});

test("after signing in, only pages of this site are opened", () => {
  expect(innerPath("/assignments/a-1")).toBe("/assignments/a-1");
  for (const bad of [null, "", "//evil.example", "https://evil.example", "/\\\\evil", "/a?x=1"]) {
    expect(innerPath(bad)).toBe("/");
  }
});

test("someone already signed in does not see the login form", async () => {
  push.mockClear();
  backend({ "POST /auth/refresh": session(person("a", "ACTIVE")) });
  show(<LoginPage />);
  await vi.waitFor(() => expect(push).toHaveBeenCalledWith("/"));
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
  fireEvent.click(screen.getByLabelText(ru.Users.sendInvitation));
  fireEvent.click(screen.getByRole("button", { name: "Пригласить 1 человека" }));
  await screen.findByText("Приглашение отправлено 1 человеку.");
  expect(sent("/admin/users/import")).toEqual({ people: [good] });
});

test("people from Excel get passwords that the administrator passes on", async () => {
  const good = { email: "a@example.org" };
  const row = { number: 2, name: "А", role: "Завуч", school: "1", email: good.email };
  const made = { name: "Асанова Айгүл", role: "TEACHER", school: null, password: "abcd-efgh-jkmn" };
  const path = "/admin/users/import/with-passwords?locale=ru";
  backend({
    "POST /admin/users/import/check": [200, [{ ...row, problems: [], person: good }]],
    "POST /admin/users/import/with-passwords": [
      201,
      { people: [{ ...made, email: good.email }], file: btoa("x") },
    ],
  });
  show(<ImportPage />);
  const file = new File(["x"], "staff.xlsx");
  fireEvent.change(screen.getByLabelText(ru.Import.choose), { target: { files: [file] } });
  fireEvent.click(
    await screen.findByRole("button", { name: "Добавить 1 человека и показать пароль" }),
  );
  await screen.findByText("abcd-efgh-jkmn");
  screen.getByRole("button", { name: ru.Passwords.download });
  expect(sent(path)).toEqual({
    people: [good],
    change_at_login: true,
  });
});

test("everyone in the list who has not signed in gets access at once", async () => {
  const waiting = { ...person("a", "ACTIVE"), is_invited: true };
  backend({
    "POST /auth/refresh": session(person("admin", "ACTIVE")),
    "GET /admin/users": [200, { items: [waiting], total: 1, page: 1 }],
    "GET /admin/schools": [200, []],
    "POST /admin/users/temporary-passwords": [409, { code: "nobody_waiting" }],
  });
  show(<UsersPage />);
  await screen.findByRole("table");
  expect(screen.queryByRole("button", { name: ru.Passwords.open })).toBeNull();
  fireEvent.change(screen.getByLabelText(ru.Users.status), { target: { value: "INVITED" } });
  fireEvent.click(await screen.findByRole("button", { name: ru.Passwords.open }));
  fireEvent.click(screen.getByText(ru.Passwords.make));
  await screen.findByText(ru.Errors.nobody_waiting);
});

test("a person changes their own password", async () => {
  const user = person("a", "ACTIVE");
  backend({ "POST /auth/refresh": session(user), "POST /auth/password/change": session(user) });
  show(<AccountPage />);
  await screen.findByText("a@example.org");
  type(ru.Account.current, "old password");
  type(ru.Fields.newPassword, "a brand new password");
  fireEvent.click(screen.getByRole("button", { name: ru.Account.changePassword }));
  await screen.findByText(ru.Toast.password);
  expect(sent("/auth/password/change")).toEqual({
    current_password: "old password",
    password: "a brand new password",
  });
  expect(screen.getByLabelText<HTMLInputElement>(ru.Account.current).value).toBe("");
});

const TODAY = {
  surveys: [],
  survey: null,
  recipients: 0,
  submitted: 0,
  days_running: 0,
  days_left: null,
  days: [],
  today: null,
  yesterday: null,
  forecast: null,
  waiting: 0,
  waiting_days: null,
  attention: [],
};
const WAITING = { kind: "WAITING", urgent: false, count: 2, schools: [] };

test("an administrator starts with the overview", async () => {
  const admin = person("boss", "ACTIVE");
  admin.membership = { role: "GORONO_ADMIN", school: null, can_view_answers: false };
  admin.mfa_enabled = true;
  backend({
    "POST /auth/refresh": session(admin),
    "GET /admin/overview": [
      200,
      {
        surveys: [
          {
            id: "as1",
            survey_id: "su1",
            title: { ru: "Весна", ky: "" },
            opens_at: "2026-12-01T00:00:00Z",
            due_at: null,
            schools: 1,
            roles: ["TEACHER"],
            recipients: 4,
            submitted: 1,
          },
        ],
        planned: [],
        ready: [{ survey_id: "su2", title: { ru: "Лето", ky: "" } }],
        schools: [],
      },
    ],
    "GET /admin/today": [200, { ...TODAY, waiting: 2, attention: [WAITING] }],
    "GET /places": [200, []],
  });
  show(<HomePage />);
  const waiting = await screen.findByText(ru.Today.WAITING.action);
  expect(waiting.getAttribute("href")).toBe("/admin/users?status=PENDING_APPROVAL");
  const link = await screen.findByRole("link", { name: "Весна" });
  expect(link.getAttribute("href")).toBe("/admin/surveys/su1/assignments/as1");
  expect(link.closest("tr")!.textContent).toContain("Преподаватель1 школаАктивный01.12.2026");
  fireEvent.click(screen.getByRole("button", { name: `${ru.Overview.more}: Весна` }));
  const results = screen.getByText(ru.Nav.results).closest("a");
  expect(results?.getAttribute("href")).toBe("/admin/results/as1");
  const ready = screen.getByRole("link", { name: "Лето" });
  expect(ready.closest("tr")!.textContent).toContain(ru.Overview.ready);
  expect(ready.getAttribute("href")).toBe("/admin/surveys/su2/assignments");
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
    staff_count: index ? 7 : 0,
  }));
  backend({
    "GET /admin/schools": [200, schools],
    "DELETE /admin/schools/s1": [200, null],
  });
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
  // Every school can go. The question says who goes with it.
  fireEvent.click(screen.getByRole("button", { name: "Удалить: Школа 2" }));
  screen.getByText(/сотрудниками \(7\) и их ответами/);
  fireEvent.click(screen.getByText(ru.Common.cancel));
  fireEvent.click(screen.getByRole("button", { name: "Удалить: Школа 1" }));
  expect(requests.some((r) => r.method === "DELETE")).toBe(false);
  fireEvent.click(screen.getByText(ru.Schools.delete, { selector: "[type=submit]" }));
  await vi.waitFor(() =>
    expect(requests.find((r) => r.method === "DELETE")?.path).toBe("/admin/schools/s1"),
  );
});

test("anyone can be deleted, after a question that says what is lost", async () => {
  const invited = { ...person("new", "ACTIVE"), is_invited: true, can_be_deleted: true };
  backend({
    "GET /admin/users": [200, { items: [invited, person("active", "ACTIVE")], total: 2, page: 1 }],
    "DELETE /admin/users/active": [200, null],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<UsersPage />);
  fireEvent.click(await screen.findByRole("button", { name: /^Удалить: new/ }));
  expect(screen.queryByText(/вместе с ответами/)).toBeNull();
  fireEvent.click(screen.getByText(ru.Common.cancel));
  fireEvent.click(screen.getByRole("button", { name: /^Удалить: active/ }));
  screen.getByText(/вместе с ответами/);
  expect(requests.some((r) => r.method === "DELETE")).toBe(false);
  fireEvent.click(screen.getByText(ru.Users.delete, { selector: "[type=submit]" }));
  await vi.waitFor(() =>
    expect(requests.find((r) => r.method === "DELETE")?.path).toBe("/admin/users/active"),
  );
  await screen.findByText(/аккаунт удалён/); // said in the corner of the window
});

test("the header shows whose account it is", async () => {
  backend({
    "POST /auth/refresh": session(person("active", "ACTIVE")),
    // Without it the bell would sign in once more, during the next test.
    "GET /notifications/unread": [200, 0],
  });
  show(<SiteHeader />);
  const own = await screen.findByRole("link", { name: "active ИмяПреподаватель" });
  expect(own.getAttribute("href")).toBe("/account");
});

test("a teacher corrects their own name and email, a new email takes the password", async () => {
  const me = person("me", "ACTIVE");
  backend({
    "POST /auth/refresh": session(me),
    "PUT /auth/me/details": [200, { ...me, last_name: "Асанова", email: "new@example.org" }],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<AccountPage />);
  fireEvent.click(await screen.findByRole("button", { name: ru.Account.edit }));
  const dialog = within(document.querySelector("dialog")!);
  expect(dialog.queryByLabelText(ru.Account.current)).toBeNull();
  const fill = (label: string, value: string) =>
    fireEvent.change(dialog.getByLabelText(label), { target: { value } });
  fill(ru.Fields.lastName, "Асанова");
  fill(ru.Fields.email, "new@example.org");
  fill(ru.Account.current, "my password");
  fireEvent.click(screen.getByText(ru.Common.save, { selector: "dialog [type=submit]" }));
  await screen.findByText(/^Асанова/, { selector: "dd" });
  expect(sent("/auth/me/details")).toMatchObject({
    last_name: "Асанова",
    email: "new@example.org",
    current_password: "my password",
  });
  screen.getByText(ru.Toast.ownEmail.replace("{email}", "new@example.org"));
});

test("the first administrator has no buttons for the others", async () => {
  const first = { ...person("first", "ACTIVE"), is_first_admin: true };
  backend({
    "GET /admin/users": [200, { items: [first], total: 1, page: 1 }],
    "GET /admin/schools": [200, []],
  });
  show(<UsersPage />);
  const row = (await screen.findByText(ru.Users.firstAdmin)).closest("tr")!;
  expect(within(row).queryAllByRole("button")).toEqual([]);
});

test("the tick to change the password is there for every position", async () => {
  backend({ "GET /admin/schools": [200, []] });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<InviteDialog onClose={() => {}} onSaved={() => {}} />);
  await screen.findByLabelText(ru.Users.changeAtLogin);
  fireEvent.change(screen.getByLabelText(ru.Fields.role), { target: { value: "GORONO_ADMIN" } });
  const tick = screen.getByLabelText<HTMLInputElement>(ru.Users.changeAtLogin);
  expect([tick.checked, tick.disabled]).toEqual([true, false]);
});

test("a person's phone code is turned on where they are edited", async () => {
  const user = person("active", "ACTIVE");
  backend({
    "GET /admin/users": [200, { items: [user], total: 1, page: 1 }],
    "GET /admin/schools": [200, [{ ...SCHOOL, code: "1", address: "", is_active: true }]],
    "GET /admin/settings": [200, { second_step_required: true }],
    "PUT /admin/users/active/details": [200, user],
    "PUT /admin/users/active/membership": [200, user],
    "PUT /admin/users/active/second-step": [200, { ...user, second_step_on: true }],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<UsersPage />);
  fireEvent.click(await screen.findByRole("button", { name: /^Изменить: active/ }));
  fireEvent.click(await screen.findByLabelText(ru.Users.askCode));
  fireEvent.click(screen.getByText(ru.Common.save));
  await vi.waitFor(() => expect(sent("/admin/users/active/second-step")).toEqual({ on: true }));
});

test("the phone code is turned on and off in one's own account", async () => {
  const user = { ...person("active", "ACTIVE"), mfa_enabled: true, asks_second_step: true };
  const off = { ...user, mfa_enabled: false, asks_second_step: false };
  backend({ "POST /auth/refresh": session(user), "POST /auth/second-step/off": [200, off] });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<AccountPage />);
  await screen.findByText(ru.Account.codeOn);
  fireEvent.click(screen.getByText(ru.Settings.turnOff));
  type(ru.SecondStep.code, "123456");
  fireEvent.click(screen.getByText(ru.Settings.turnOff, { selector: "[type=submit]" }));
  await screen.findByText(ru.Account.codeOff);
  expect(sent("/auth/second-step/off")).toEqual({ code: "123456" });
  expect(screen.getByText(ru.Settings.turnOn).getAttribute("href")).toBe("/second-step");
});

test("all schools at once also reach those who have no school", async () => {
  const schools = ["10", "2", "1"].map((n) => ({
    ...SCHOOL,
    id: `s${n}`,
    name_ru: `Школа ${n}`,
    code: n,
    address: "",
    is_active: true,
    staff_count: 0,
  }));
  const survey = { id: "v", kind: "REGULAR", versions: [] } as unknown as Survey;
  const audience = "/admin/assignments/audience";
  backend({ [`POST ${audience}`]: [200, { recipients: 7 }] });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<AssignForm survey={survey} schools={schools} onCreated={() => {}} />);
  fireEvent.change(screen.getByLabelText(`${ru.Assign.due}: ${ru.Assign.date}`), {
    target: { value: "2095-01-01" },
  });
  const sentAudience = async () => {
    fireEvent.click(screen.getAllByText(ru.Assign.submit, { selector: "[type=submit]" })[0]!);
    await screen.findByText(ru.Assign.confirmTitle);
    fireEvent.click(screen.getByText(ru.Common.cancel));
    return requests.filter((r) => r.path === audience).at(-1)!.body as {
      roles: string[];
      school_ids: string[];
    };
  };
  const [everyRole, everySchool] = screen.getAllByLabelText(ru.Assign.selectAll);
  const names = screen.getAllByRole("checkbox").map((box) => box.parentElement!.textContent);
  expect(names.filter((name) => /^Школа/.test(name!))).toEqual(["Школа 1", "Школа 2", "Школа 10"]);

  fireEvent.click(everySchool!);
  expect(await sentAudience()).toMatchObject({
    roles: ["TEACHER", "SCHOOL_DEPUTY", "SCHOOL_DIRECTOR", "SCHOOL_ORGANIZER"],
    school_ids: [],
  });
  fireEvent.click(everyRole!);
  const everyone = await sentAudience();
  expect(everyone.roles).toContain("DEVELOPMENT_SPECIALIST");
  expect(everyone.school_ids).toEqual([]);

  fireEvent.click(screen.getByLabelText("Школа 2"));
  expect((everySchool as HTMLInputElement).indeterminate).toBe(true);
  expect((await sentAudience()).school_ids).toEqual(["s1", "s10"]);
  fireEvent.click(everySchool!);
  fireEvent.click(everySchool!);
  expect((screen.getByLabelText("Школа 1") as HTMLInputElement).checked).toBe(false);
});

test("every survey is given with a start and an end, a permanent one too", async () => {
  const survey = { id: "v", kind: "PERMANENT", versions: [] } as unknown as Survey;
  backend({
    "POST /admin/assignments/audience": [200, { recipients: 7 }],
    "POST /admin/assignments": [201, {}],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<AssignForm survey={survey} schools={[]} onCreated={() => {}} />);
  fireEvent.click(screen.getByLabelText(ru.Roles.TEACHER));
  const field = (name: "opens" | "due", part: "date" | "time") =>
    screen.getByLabelText(`${ru.Assign[name]}: ${ru.Assign[part]}`) as HTMLInputElement;
  const opens = field("opens", "date");
  const due = field("due", "date");
  expect(opens.value).toMatch(/^\d{4}-\d\d-\d\d$/); // today
  expect([opens.required, due.required]).toEqual([true, true]);
  fireEvent.change(opens, { target: { value: "2095-01-01" } });
  expect(due.min).toBe("2095-01-01");
  fireEvent.change(due, { target: { value: "2095-02-01" } });
  fireEvent.change(field("opens", "time"), { target: { value: "09:30" } });
  expect(field("due", "time").value).toBe("23:59");
  const submits = () => screen.getAllByText(ru.Assign.submit, { selector: "[type=submit]" });
  fireEvent.click(submits()[0]!);
  await screen.findByText(ru.Assign.confirmTitle);
  fireEvent.click(submits()[1]!);
  await vi.waitFor(() =>
    expect(sent("/admin/assignments")).toMatchObject({
      opens_at: "2095-01-01T09:30:00+06:00",
      due_at: "2095-02-01T23:59:00+06:00",
      max_attempts: 1,
    }),
  );
});

test("a published survey without answers returns to drafts after a confirmation", async () => {
  const survey = (id: string, can_unpublish: boolean) => ({
    id,
    code: id,
    kind: "PERIODIC",
    anonymity_mode: "IDENTIFIED",
    status: "PUBLISHED",
    title: { ru: id, ky: "" },
    versions: [{ version_number: 1 }],
    can_unpublish,
  });
  const path = "/admin/surveys/quiet/unpublish";
  backend({
    "GET /admin/surveys": [200, [survey("quiet", true), survey("answered", false)]],
    [`POST ${path}`]: [200, survey("quiet", false)],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<SurveysPage />);
  fireEvent.click(await screen.findByRole("button", { name: "Вернуть в черновики: quiet" }));
  expect(screen.queryByRole("button", { name: "Вернуть в черновики: answered" })).toBeNull();
  expect(requests.some((r) => r.path === path)).toBe(false);
  fireEvent.click(screen.getByText(ru.Surveys.unpublish, { selector: "[type=submit]" }));
  await vi.waitFor(() => expect(requests.some((r) => r.path === path)).toBe(true));
});

test("a second director of a school is refused, and the first one is named", async () => {
  const waiting = person("wait", "PENDING_APPROVAL");
  backend({
    "GET /admin/users": [200, { items: [waiting], total: 1, page: 1 }],
    "GET /admin/schools": [200, []],
    [`POST /admin/users/${waiting.id}/approve`]: [
      409,
      { code: "director_taken", details: { name: "Абдиева Элмира" } },
    ],
  });
  show(<UsersPage />);
  fireEvent.click(await screen.findByText(ru.Users.approve));
  const alert = await screen.findByRole("alert");
  expect(alert.textContent).toBe(ru.Errors.director_taken.replace("{name}", "Абдиева Элмира"));
});

test("users are narrowed by place, then school, position and status", async () => {
  const place = (id: string, parent_id: string | null) => ({
    id,
    parent_id,
    name_ru: id,
    name_ky: id,
  });
  const places = [place("Область", null), place("Район", "Область"), place("Город", "Область")];
  const schools = [
    { ...SCHOOL, place_id: "Район" },
    { ...SCHOOL, id: "s2", name_ru: "Школа 2", place_id: "Город" },
  ];
  backend({
    "GET /places": [200, [...places, place("Село", "Район")]],
    "GET /admin/schools": [200, schools],
    "GET /admin/users": [200, { items: [], total: 0, page: 1 }],
  });
  show(<UsersPage />);
  await screen.findByLabelText(ru.Places.district);
  const asked = () => requests.filter((r) => r.path.startsWith("/admin/users")).at(-1)!.path;
  type(ru.Places.district, "Район");
  await vi.waitFor(() =>
    expect(new URLSearchParams(asked().split("?")[1]).get("place_id")).toBe("Район"),
  );
  const labels = [...document.querySelectorAll(".filters label")].map((label) => label.textContent);
  expect(labels).toEqual([
    ru.Places.district,
    ru.Places.village,
    ru.Fields.school,
    ru.Fields.role,
    ru.Users.status,
    ru.Users.search,
  ]);
  type(ru.Fields.school, "s1");
  await vi.waitFor(() => expect(asked()).toContain("school_id=s1"));
  // A school of another place does not stay chosen.
  type(ru.Places.district, "Город");
  await vi.waitFor(() => expect(asked()).not.toContain("school_id"));
});

test("a village shortens the list of schools, and a new school gets its place", async () => {
  const place = (id: string, parent_id: string | null) => ({
    id,
    parent_id,
    name_ru: id,
    name_ky: id,
  });
  const places = [
    place("Нарынская область", null),
    place("Кочкорский район", "Нарынская область"),
    place("город Нарын", "Нарынская область"),
    place("Кок-Джар", "Кочкорский район"),
    place("Туз", "Кочкорский район"),
  ];
  const schools = [
    { ...SCHOOL, place_id: "Кок-Джар" },
    { ...SCHOOL, id: "s2", name_ru: "Школа 2", place_id: "Туз", address: "улица Ленина, 2" },
    { ...SCHOOL, id: "s3", name_ru: "Школа 3", place_id: "город Нарын" },
  ].map((school) => ({ address: "", ...school, code: school.id, is_active: true }));
  backend({
    "GET /places": [200, places],
    "GET /schools": [200, schools],
    "GET /admin/schools": [200, schools],
    "POST /admin/schools": [201, schools[0]],
  });
  const names = () =>
    within(screen.getByLabelText(ru.Fields.school))
      .getAllByRole("option")
      .slice(1)
      .map((option) => option.textContent);
  show(<RegisterPage />);
  await screen.findByLabelText(ru.Places.district);
  expect(screen.queryByLabelText(ru.Places.oblast)).toBeNull();
  expect(names()).toHaveLength(3);
  type(ru.Places.district, "Кочкорский район");
  expect(names()).toEqual(["Школа 1 (Кок-Джар)", "Школа 2 (Туз)"]);
  type(ru.Places.village, "Туз");
  expect(names()).toEqual(["Школа 2 (Туз)"]);
  // The only school of the village is chosen at once, together with its address.
  expect((screen.getByLabelText(ru.Fields.school) as HTMLSelectElement).value).toBe("s2");
  screen.getByText(/Нарынская область, Кочкорский район, Туз, улица Ленина, 2/);
  type(ru.Places.district, "город Нарын");
  expect(screen.queryByLabelText(ru.Places.village)).toBeNull();
  expect(names()).toEqual(["Школа 3 (город Нарын)"]);
  cleanup();

  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<SchoolsPage />);
  await screen.findByText(/Кочкорский район, Туз/);
  type(ru.Schools.search, "школа 3");
  expect(screen.queryByText("Школа 1")).toBeNull();
  fireEvent.click(screen.getByText(ru.Schools.add));
  const dialog = within(document.querySelector("dialog")!);
  const choose = (label: string, value: string) =>
    fireEvent.change(dialog.getByLabelText(label), { target: { value } });
  expect((dialog.getByLabelText(ru.Places.oblast) as HTMLSelectElement).value).toBe(
    "Нарынская область",
  );
  const value = (label: string) => (dialog.getByLabelText(label) as HTMLInputElement).value;
  // The only school of the village fills the form in; it cannot be overwritten by accident.
  choose(ru.Places.district, "Кочкорский район");
  expect(value(ru.Fields.school)).toBe("");
  choose(ru.Places.village, "Туз");
  expect(value(ru.Fields.school)).toBe("s2");
  expect(value(ru.Schools.address)).toBe("улица Ленина, 2");
  expect(value(ru.Schools.nameRu)).toBe("Школа 2");
  expect(value(ru.Schools.code)).toBe("s2");
  expect(dialog.getByLabelText(ru.Schools.nameRu)).toHaveProperty("readOnly", true);
  dialog.getByText(ru.Schools.editThis);
  choose(ru.Fields.school, "");
  expect(value(ru.Schools.address) + value(ru.Schools.nameRu) + value(ru.Schools.code)).toBe("");
  choose(ru.Schools.code, "9");
  choose(ru.Schools.nameRu, "Школа 9");
  choose(ru.Schools.nameKy, "Мектеп 9");
  choose(ru.Places.district, "Кочкорский район");
  choose(ru.Places.village, "Кок-Джар");
  choose(ru.Fields.school, "");
  choose(ru.Schools.code, "9");
  choose(ru.Schools.nameRu, "Школа 9");
  choose(ru.Schools.nameKy, "Мектеп 9");
  choose(ru.Schools.address, "улица Мира, 1");
  dialog.getByText(/Нарынская область, Кочкорский район, Кок-Джар, улица Мира, 1/);
  const order = [...document.querySelectorAll("dialog label")].map((label) => label.textContent);
  expect(order).toEqual([
    ru.Places.oblast,
    ru.Places.district,
    ru.Places.village,
    ru.Fields.school,
    ru.Schools.address,
    ru.Schools.nameRu,
    ru.Schools.nameKy,
    ru.Schools.code,
  ]);
  fireEvent.click(dialog.getByText(ru.Common.save));
  await vi.waitFor(() =>
    expect(requests.find((r) => r.method === "POST" && r.path === "/admin/schools")?.body).toEqual(
      expect.objectContaining({ code: "9", place_id: "Кок-Джар", address: "улица Мира, 1" }),
    ),
  );
});

test("signing out leads to the main page, not to the login page", async () => {
  backend({
    "POST /auth/refresh": session(person("active", "ACTIVE")),
    "POST /auth/logout": [200, null],
  });
  show(
    <>
      <SiteHeader />
      <AccountPage />
    </>,
  );
  fireEvent.click(await screen.findByRole("button", { name: ru.Nav.logout }));
  await vi.waitFor(() => expect(push).toHaveBeenCalledWith("/"));
  await vi.waitFor(() => expect(document.querySelector(".side")).toBeNull());
  expect(push.mock.calls.flat()).not.toContain("/login");
});

test("the map tells about the school that was chosen", async () => {
  const school = { ...SCHOOL, address: "улица Мира, 1" };
  backend({
    "GET /places": [200, []],
    "GET /schools": [200, [school, { ...school, id: "s2", name_ru: "Школа 2" }]],
    "GET /schools/locations": [
      200,
      [{ school_id: "s1", latitude: 41.43, longitude: 76, exact: false }],
    ],
  });
  show(
    <SchoolMap
      progress={[{ school: SCHOOL, recipients: 4, submitted: 1 }]}
      schoolsWithStaff={[{ ...school, code: "1", is_active: true, staff_count: 7 }]}
    />,
  );
  const list = await screen.findByLabelText<HTMLSelectElement>(ru.Map.school);
  expect([...list.options].map((option) => option.text)).toEqual([ru.Map.choose, "Школа 1"]);
  fireEvent.change(list, { target: { value: "s1" } });
  const card = screen.getByRole("status");
  expect(card.textContent).toContain("Школа 1улица Мира, 1Сотрудников: 7Ответы: 1 из 4 · 25%");
  expect(card.textContent).toContain(ru.Map.approximate);
});

test("the map marks the school of the person, and has a tab for everyone", async () => {
  backend({
    "POST /auth/refresh": session(person("active", "ACTIVE")),
    "GET /places": [200, []],
    "GET /schools": [200, [{ ...SCHOOL, address: "" }]],
    "GET /schools/locations": [
      200,
      [{ school_id: "s1", latitude: 41.43, longitude: 76, exact: true }],
    ],
  });
  show(
    <>
      <SiteHeader />
      <MapPage />
    </>,
  );
  expect((await screen.findByRole("link", { name: ru.Nav.map })).getAttribute("href")).toBe("/map");
  const own = await screen.findByText(`${ru.Map.yours}:`, { exact: false });
  expect(own.textContent).toBe("Ваша школа: Школа 1");
  expect(document.querySelector(".map-pin")).toBeTruthy();
  expect(requests.some(({ path }) => path.startsWith("/admin"))).toBe(false);
});

test("the texts of the site are divided by where they stand", async () => {
  const letters = {
    ru: { "Mail.RESET.subject": "Новый пароль — Гороно", "Mail.RESET.body": "Ссылка: {link}" },
    ky: { "Mail.RESET.subject": "Жаңы сырсөз — Гороно", "Mail.RESET.body": "Шилтеме: {link}" },
  };
  const changed = { ru: { "Nav.logout": "Выход" }, ky: {} };
  backend({ "GET /admin/texts": [200, { changed, letters }] });
  show(<TextsPage />);
  const cell = (text: string) => screen.queryByText(text, { selector: "td" });
  const { groups, parts } = ru.Texts;
  await screen.findByRole("rowheader", { name: parts.logo });
  expect(cell(ru.App.place)).toBeTruthy();
  expect(cell(ru.Schools.add)).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: groups.schools }));
  screen.getByRole("rowheader", { name: ru.Schools.title });
  expect(cell(ru.Schools.add)).toBeTruthy();
  expect(cell(ru.App.place)).toBeNull();

  fireEvent.click(screen.getByRole("button", { name: groups.letters }));
  screen.getByRole("rowheader", { name: "Новый пароль — Гороно" });

  // What was changed says where it stands, and so does what was found.
  fireEvent.click(screen.getByRole("button", { name: `${groups.changed} 1` }));
  screen.getByRole("rowheader", { name: `${groups.menu} → ${parts.menu}` });
  expect(cell("Выход")).toBeTruthy();
  fireEvent.change(screen.getByLabelText(ru.Texts.search), {
    target: { value: "шилтеме: {link}" },
  });
  screen.getByRole("rowheader", { name: `${groups.letters} → Новый пароль — Гороно` });
  screen.getByText("Найдено: 1");
});

test("an administrator changes a text of the site", async () => {
  const letters = { ru: { "Mail.due": "До {due}." }, ky: { "Mail.due": "Мөөнөтү {due}." } };
  backend({
    "GET /admin/texts": [200, { changed: { ru: {}, ky: {} }, letters }],
    "PUT /admin/texts": [
      200,
      { changed: { ru: { "Users.import": "Из таблицы" }, ky: {} }, letters },
    ],
  });
  HTMLDialogElement.prototype.showModal ??= () => {};
  HTMLDialogElement.prototype.close ??= () => {};
  show(<TextsPage />);
  fireEvent.change(await screen.findByLabelText(ru.Texts.search), {
    target: { value: ru.Users.import.toUpperCase() },
  });
  const rows = await screen.findAllByRole("button", {
    name: `${ru.Texts.edit}: ${ru.Users.import}`,
  });
  fireEvent.click(rows.at(-1)!);
  const field = screen.getByLabelText("Русский", { selector: "textarea" });
  fireEvent.change(field, { target: { value: "Сломано {x}" } });
  fireEvent.click(screen.getByText(ru.Common.save));
  await screen.findByText(ru.Errors.bad_text);
  expect(requests.some((r) => r.method === "PUT")).toBe(false);

  fireEvent.change(field, { target: { value: "Из таблицы" } });
  fireEvent.click(screen.getByText(ru.Common.save));
  await vi.waitFor(() => expect(refresh).toHaveBeenCalled());
  const { body } = requests.find((r) => r.method === "PUT")!;
  expect(body).toMatchObject({ ru: "Из таблицы", ky: null });
});
