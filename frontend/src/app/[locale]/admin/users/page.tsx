"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { Dialog } from "@/components/dialog";
import { ErrorMessage, Field, Form, Select, useAction } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { Pager } from "@/components/pager";
import { apiFetch } from "@/lib/api";
import {
  fullName,
  hasSchool,
  RESPONDENT_ROLES,
  ROLES,
  schoolName,
  USER_STATUSES,
  type Page,
  type Role,
  type School,
  type User,
  type UserStatus,
} from "@/lib/types";
import { useApi } from "@/lib/use-api";

type Action = "invite" | "approve" | "reject" | "suspend" | "unsuspend" | "change";

const ACTIONS: Record<UserStatus, Action[]> = {
  EMAIL_UNVERIFIED: [],
  PENDING_APPROVAL: ["approve", "reject", "change"],
  ACTIVE: ["change", "suspend"],
  REJECTED: ["approve"],
  SUSPENDED: ["unsuspend", "change"],
};

const actionsFor = (user: User): Action[] =>
  user.is_invited ? ["invite", ...ACTIONS.ACTIVE] : ACTIONS[user.status];

type Open = { user: User; action: "reject" | "suspend" | "change" | "grant" | "revoke" };

export default function UsersPage() {
  const t = useTranslations();
  const locale = useLocale();
  const { user: me } = useAuth();
  const [filter, setFilter] = useState({ status: "PENDING_APPROVAL", q: "" });
  const [cursor, setCursor] = useState<string | null>(null);
  const [open, setOpen] = useState<Open | null>(null);
  const [adding, setAdding] = useState(false);
  const [invited, setInvited] = useState<string | null>(null);
  const { busy, error, run } = useAction();

  const params = new URLSearchParams();
  if (filter.status) params.set("status", filter.status);
  if (filter.q) params.set("q", filter.q);
  if (cursor) params.set("cursor", cursor);
  const users = useApi<Page<User>>(`/admin/users?${params}`);

  async function post(user: User, action: Exclude<Action, "change">) {
    await apiFetch(`/admin/users/${user.id}/${action}`, { method: "POST" });
    setInvited(action === "invite" ? user.email : null);
    setOpen(null);
    users.reload();
  }

  async function setAnswersAccess(user: User, allowed: boolean) {
    const path = `/admin/users/${user.id}/answers-access`;
    await apiFetch(path, { method: "PUT", body: { allowed } });
    setOpen(null);
    users.reload();
  }

  /** Only someone who sees answers may let another administrator see them. */
  function accessAction(user: User): "grant" | "revoke" | null {
    if (!me?.membership?.can_view_answers || user.status !== "ACTIVE") return null;
    if (user.membership?.role !== "GORONO_ADMIN") return null;
    return user.membership.can_view_answers ? "revoke" : "grant";
  }

  function start(user: User, action: Action) {
    if (action === "approve" || action === "unsuspend" || action === "invite") void run(() => post(user, action));
    else setOpen({ user, action });
  }

  return (
    <>
      <h1>{t("Users.title")}</h1>
      <div className="actions">
        <button type="button" onClick={() => setAdding(true)}>
          {t("Users.add")}
        </button>
      </div>
      {invited && <p role="status">{t("Users.invitationSent", { email: invited })}</p>}
      <form
        className="filters"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          const data = new FormData(event.currentTarget);
          setCursor(null);
          setFilter({ status: String(data.get("status")), q: String(data.get("q")).trim() });
        }}
      >
        <Field name="q" type="search" label={t("Users.search")} maxLength={100} />
        <Select
          name="status"
          label={t("Users.status")}
          value={filter.status}
          onChange={(event) => {
            setCursor(null);
            setFilter({ ...filter, status: event.currentTarget.value });
          }}
        >
          <option value="">{t("Users.all")}</option>
          {USER_STATUSES.map((status) => (
            <option key={status} value={status}>
              {t(`UserStatus.${status}`)}
            </option>
          ))}
        </Select>
        <button type="submit">{t("Users.find")}</button>
      </form>
      <ErrorMessage error={error} />

      {!users.data && <LoadState error={users.error} reload={users.reload} />}
      {users.data?.items.length === 0 && <p role="status">{t("Users.empty")}</p>}
      {!!users.data?.items.length && (
        <table>
          <thead>
            <tr>
              <th scope="col">{t("Users.name")}</th>
              <th scope="col">{t("Fields.role")}</th>
              <th scope="col">{t("Users.status")}</th>
              <th scope="col">{t("Users.actions")}</th>
            </tr>
          </thead>
          <tbody>
            {users.data.items.map((user) => (
              <tr key={user.id}>
                <td>
                  <strong>{fullName(user)}</strong>
                  <br />
                  {user.email}
                </td>
                <td>
                  {user.membership && t(`Roles.${user.membership.role}`)}
                  {user.membership?.school && (
                    <>
                      <br />
                      {schoolName(user.membership.school, locale)}
                    </>
                  )}
                  {user.membership?.can_view_answers && (
                    <>
                      <br />
                      {t("Users.seesAnswers")}
                    </>
                  )}
                </td>
                <td>{t(user.is_invited ? "Users.invited" : `UserStatus.${user.status}`)}</td>
                <td>
                  {user.id === me?.id ? (
                    t("Users.you")
                  ) : (
                    <div className="actions">
                      {actionsFor(user).map((action, index) => (
                        <button
                          key={action}
                          type="button"
                          className={index || user.status === "ACTIVE" ? "secondary" : undefined}
                          disabled={busy}
                          aria-label={`${t(`Users.${action}`)}: ${fullName(user)}`}
                          onClick={() => start(user, action)}
                        >
                          {t(`Users.${action}`)}
                        </button>
                      ))}
                      <AccessButton
                        action={accessAction(user)}
                        name={fullName(user)}
                        onClick={(action) => setOpen({ user, action })}
                      />
                    </div>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pager cursor={cursor} next={users.data?.next_cursor ?? null} go={setCursor} />

      {adding && (
        <InviteDialog
          onClose={() => setAdding(false)}
          onSaved={(email) => {
            setAdding(false);
            setInvited(email);
            setCursor(null);
            setFilter({ status: "ACTIVE", q: "" });
            users.reload();
          }}
        />
      )}
      {open?.action === "change" && (
        <MembershipDialog
          user={open.user}
          onClose={() => setOpen(null)}
          onSaved={() => {
            setOpen(null);
            users.reload();
          }}
        />
      )}
      {(open?.action === "reject" || open?.action === "suspend") && (
        <ConfirmDialog
          title={t(`Users.${open.action}Question`)}
          text={t(`Users.${open.action}Text`, { name: fullName(open.user) })}
          confirm={t(`Users.${open.action}`)}
          onClose={() => setOpen(null)}
          onConfirm={() => post(open.user, open.action as "reject" | "suspend")}
        />
      )}
      {(open?.action === "grant" || open?.action === "revoke") && (
        <ConfirmDialog
          title={t(`Users.${open.action}Question`)}
          text={t(`Users.${open.action}Text`, { name: fullName(open.user) })}
          confirm={t(`Users.${open.action}`)}
          onClose={() => setOpen(null)}
          onConfirm={() => setAnswersAccess(open.user, open.action === "grant")}
        />
      )}
    </>
  );
}

type AccessProps = {
  action: "grant" | "revoke" | null;
  name: string;
  onClick: (action: "grant" | "revoke") => void;
};

function AccessButton({ action, name, onClick }: AccessProps) {
  const t = useTranslations("Users");
  if (!action) return null;
  return (
    <button
      type="button"
      className="secondary"
      aria-label={`${t(action)}: ${name}`}
      onClick={() => onClick(action)}
    >
      {t(action)}
    </button>
  );
}

type ConfirmProps = {
  title: string;
  text: string;
  confirm: string;
  onClose: () => void;
  onConfirm: () => Promise<void>;
};

function ConfirmDialog({ title, text, confirm, onClose, onConfirm }: ConfirmProps) {
  const t = useTranslations("Common");
  return (
    <Dialog title={title} onClose={onClose}>
      <Form
        submit={confirm}
        onSubmit={onConfirm}
        actions={
          <button type="button" className="secondary" onClick={onClose}>
            {t("cancel")}
          </button>
        }
      >
        <p>{text}</p>
      </Form>
    </Dialog>
  );
}

type MembershipProps = { user: User; onClose: () => void; onSaved: () => void };

function MembershipDialog({ user, onClose, onSaved }: MembershipProps) {
  const t = useTranslations();
  const schools = useApi<School[]>("/admin/schools");
  const [role, setRole] = useState<Role>(user.membership?.role ?? "TEACHER");
  const currentId = user.membership?.school?.id;

  return (
    <Dialog title={t("Users.changeTitle")} onClose={onClose}>
      <p>{fullName(user)}</p>
      {!schools.data ? (
        <LoadState error={schools.error} reload={schools.reload} />
      ) : (
        <Form
          submit={t("Common.save")}
          onSubmit={async (values) => {
            await apiFetch(`/admin/users/${user.id}/membership`, {
              method: "PUT",
              body: { role, school_id: values.school_id ?? null },
            });
            onSaved();
          }}
          actions={
            <button type="button" className="secondary" onClick={onClose}>
              {t("Common.cancel")}
            </button>
          }
        >
          <RoleAndSchool roles={ROLES} schools={schools.data} role={role} setRole={setRole} currentId={currentId} />
        </Form>
      )}
    </Dialog>
  );
}

type RoleAndSchoolProps = {
  roles: Role[];
  schools: School[];
  role: Role;
  setRole: (role: Role) => void;
  currentId?: string;
};

function RoleAndSchool({ roles, schools, role, setRole, currentId }: RoleAndSchoolProps) {
  const t = useTranslations();
  const locale = useLocale();
  return (
    <>
      <Select
        label={t("Fields.role")}
        value={role}
        onChange={(event) => setRole(event.currentTarget.value as Role)}
      >
        {roles.map((value) => (
          <option key={value} value={value}>
            {t(`Roles.${value}`)}
          </option>
        ))}
      </Select>
      {hasSchool(role) && (
        <Select
          name="school_id"
          label={t("Fields.school")}
          defaultValue={currentId ?? ""}
          required
        >
          <option value="" disabled>
            {t("Fields.choose")}
          </option>
          {schools
            .filter((school) => school.is_active || school.id === currentId)
            .map((school) => (
              <option key={school.id} value={school.id}>
                {schoolName(school, locale)}
              </option>
            ))}
        </Select>
      )}
    </>
  );
}

type InviteProps = { onClose: () => void; onSaved: (email: string) => void };

function InviteDialog({ onClose, onSaved }: InviteProps) {
  const t = useTranslations();
  const locale = useLocale();
  const schools = useApi<School[]>("/admin/schools");
  const [role, setRole] = useState<Role>("TEACHER");

  return (
    <Dialog title={t("Users.add")} onClose={onClose}>
      {!schools.data ? (
        <LoadState error={schools.error} reload={schools.reload} />
      ) : (
        <Form
          submit={t("Users.sendInvitation")}
          onSubmit={async (values) => {
            const user = await apiFetch<User>("/admin/users", {
              method: "POST",
              body: { ...values, role, school_id: values.school_id ?? null },
            });
            onSaved(user.email);
          }}
          actions={
            <button type="button" className="secondary" onClick={onClose}>
              {t("Common.cancel")}
            </button>
          }
        >
          <Field name="last_name" label={t("Fields.lastName")} maxLength={100} required />
          <Field name="first_name" label={t("Fields.firstName")} maxLength={100} required />
          <Field name="middle_name" label={t("Fields.middleName")} maxLength={100} />
          <RoleAndSchool
            roles={RESPONDENT_ROLES}
            schools={schools.data}
            role={role}
            setRole={setRole}
          />
          <Field
            name="email"
            type="email"
            label={t("Fields.email")}
            hint={t("Users.emailHint")}
            required
          />
          <Select name="locale" label={t("Users.emailLanguage")} defaultValue={locale}>
            <option value="ky">Кыргызча</option>
            <option value="ru">Русский</option>
          </Select>
        </Form>
      )}
    </Dialog>
  );
}
