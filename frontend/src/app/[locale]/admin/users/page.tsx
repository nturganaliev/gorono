"use client";

import { useLocale, useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { ErrorMessage, Field, Select, useAction } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { Pager } from "@/components/pager";
import { EditDialog, InviteDialog } from "@/components/users/dialogs";
import { OwnDetailsDialog } from "@/components/users/own-details";
import { getsInvitation, ResetDialog } from "@/components/users/reset-dialog";
import { WaitingDialog } from "@/components/users/waiting-dialog";
import { Pill } from "@/components/pill";
import { SchoolFilter } from "@/components/place-select";
import { Link } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import { query } from "@/lib/results";
import {
  fullName,
  ROLES,
  schoolName,
  USER_STATUSES,
  type Page,
  type School,
  type User,
  type UserStatus,
} from "@/lib/types";
import { usePage } from "@/lib/paging";
import { useApi } from "@/lib/use-api";
import { toast } from "@/components/toasts";

type Action =
  "resetPassword" | "approve" | "reject" | "suspend" | "unsuspend" | "change" | "delete";

const ACTIONS: Record<UserStatus, Action[]> = {
  EMAIL_UNVERIFIED: ["approve", "change", "resetPassword"],
  PENDING_APPROVAL: ["approve", "reject", "change", "resetPassword"],
  ACTIVE: ["change", "resetPassword", "suspend"],
  REJECTED: ["approve"],
  SUSPENDED: ["unsuspend", "change"],
};

const actionsFor = (user: User): Action[] =>
  user.is_invited ? ["change", "resetPassword", "delete"] : [...ACTIONS[user.status], "delete"];

type Open = {
  user: User;
  action: Exclude<Action, "unsuspend"> | "grant" | "revoke";
};

const FILTERS = { place_id: "", school_id: "", role: "", status: "", q: "" };

/** The bell and the overview open those who wait for approval, also from this very page. */
export default function UsersPage() {
  const status = useSearchParams().get("status") ?? "";
  return <Users key={status} status={status} />;
}

function Users({ status }: { status: string }) {
  const t = useTranslations();
  const locale = useLocale();
  const { user: me } = useAuth();
  const [own, setOwn] = useState(false);
  const [filter, setFilter] = useState({ ...FILTERS, status });
  const pages = usePage();
  const [open, setOpen] = useState<Open | null>(null);
  const [adding, setAdding] = useState(false);
  const [waiting, setWaiting] = useState(false);
  const { busy, error, run } = useAction();

  // Invited people have an active account; what sets them apart is that nobody has entered it.
  const isInvited = filter.status === "INVITED";
  const wanted = isInvited ? { ...filter, status: "", invited: "true" } : filter;
  const users = useApi<Page<User>>(
    `/admin/users${query({ ...wanted, page: String(pages.page), limit: String(pages.size) })}`,
  );
  const list = users.latest;
  const schools = useApi<School[]>("/admin/schools");

  function change(values: Partial<typeof FILTERS>) {
    pages.go(1);
    setFilter({ ...filter, ...values });
  }

  async function post(user: User, action: Exclude<Action, "change" | "resetPassword">) {
    const path = `/admin/users/${user.id}`;
    if (action === "delete") await apiFetch(path, { method: "DELETE" });
    else await apiFetch(`${path}/${action}`, { method: "POST" });
    toast(action, { name: fullName(user) });
    setOpen(null);
    users.reload();
  }

  async function setAnswersAccess(user: User, allowed: boolean) {
    const path = `/admin/users/${user.id}/answers-access`;
    await apiFetch(path, { method: "PUT", body: { allowed } });
    toast(allowed ? "grant" : "revoke", { name: fullName(user) });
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
    // Nobody has shown that an unconfirmed address is really theirs, so ask first.
    const known = user.status !== "EMAIL_UNVERIFIED";
    if ((action === "approve" && known) || action === "unsuspend") {
      void run(() => post(user, action));
    } else setOpen({ user, action });
  }

  return (
    <>
      <h1>{t("Users.title")}</h1>
      <div className="actions">
        <button type="button" onClick={() => setAdding(true)}>
          {t("Users.add")}
        </button>
        <Link href="/admin/users/import" className="button secondary">
          {t("Users.import")}
        </Link>
      </div>
      <form
        className="filters"
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          change({ q: String(new FormData(event.currentTarget).get("q")).trim() });
        }}
      >
        <SchoolFilter
          schools={schools.data ?? []}
          place={filter.place_id}
          school={filter.school_id}
          onChange={change}
        />
        <Select
          label={t("Fields.role")}
          value={filter.role}
          onChange={(event) => change({ role: event.currentTarget.value })}
        >
          <option value="">{t("Results.anyRole")}</option>
          {ROLES.map((role) => (
            <option key={role} value={role}>
              {t(`Roles.${role}`)}
            </option>
          ))}
        </Select>
        <Select
          name="status"
          label={t("Users.status")}
          value={filter.status}
          onChange={(event) => change({ status: event.currentTarget.value })}
        >
          <option value="">{t("Users.all")}</option>
          {USER_STATUSES.map((status) => (
            <option key={status} value={status}>
              {t(`UserStatus.${status}`)}
            </option>
          ))}
          <option value="INVITED">{t("Users.invited")}</option>
        </Select>
        <Field name="q" type="search" label={t("Users.search")} maxLength={100} />
        <button type="submit">{t("Users.find")}</button>
      </form>
      <ErrorMessage error={error} />

      {!list && <LoadState error={users.error} reload={users.reload} />}
      {isInvited && !!list?.total && (
        <div className="actions">
          <button type="button" className="secondary" onClick={() => setWaiting(true)}>
            {t("Passwords.open")}
          </button>
        </div>
      )}
      {list?.items.length === 0 && (
        <p role="status" className="empty">
          {t("Users.empty")}
        </p>
      )}
      {!!list?.items.length && (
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
            {list.items.map((user) => (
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
                <td>
                  <Pill state={user.is_invited ? "INVITED" : user.status}>
                    {t(user.is_invited ? "Users.invited" : `UserStatus.${user.status}`)}
                  </Pill>
                </td>
                <td>
                  {user.id === me?.id ? (
                    <div className="actions">
                      <button
                        type="button"
                        className="secondary small"
                        onClick={() => setOwn(true)}
                      >
                        {t("Users.change")}
                      </button>
                      {t("Users.you")}
                    </div>
                  ) : user.is_first_admin ? (
                    t("Users.firstAdmin")
                  ) : (
                    <div className="actions">
                      {actionsFor(user).map((action, index) => (
                        <button
                          key={action}
                          type="button"
                          className={
                            index || user.status === "ACTIVE" ? "secondary small" : "small"
                          }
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
      {list && <Pager {...pages} page={list.page} total={list.total} />}

      {waiting && (
        <WaitingDialog
          filter={{
            place_id: filter.place_id,
            school_id: filter.school_id,
            role: filter.role,
            q: filter.q,
          }}
          onClose={() => {
            setWaiting(false);
            users.reload();
          }}
          onSent={(count) => {
            toast("invitedAgain", { count });
            setWaiting(false);
          }}
        />
      )}
      {adding && (
        <InviteDialog
          onClose={() => setAdding(false)}
          onSaved={(email) => {
            setAdding(false);
            if (email) toast("invited", { email });
            change(FILTERS);
            users.reload();
          }}
        />
      )}
      {own && me && (
        <OwnDetailsDialog
          user={me}
          onClose={() => setOwn(false)}
          onSaved={(saved) => {
            const moved = saved.email !== me.email;
            toast(moved ? "ownEmail" : "ownSaved", { email: saved.email });
            setOwn(false);
            users.reload();
          }}
        />
      )}
      {open?.action === "change" && (
        <EditDialog
          user={open.user}
          onClose={() => setOpen(null)}
          onSaved={(saved) => {
            const moved = saved.email !== open.user.email;
            // A blocked person is not written to.
            const text = saved.status === "SUSPENDED" ? "userMovedQuietly" : "userMoved";
            toast(moved ? text : "userSaved", { name: fullName(saved), email: saved.email });
            setOpen(null);
            users.reload();
          }}
        />
      )}
      {open?.action === "resetPassword" && (
        <ResetDialog
          user={open.user}
          onClose={() => {
            setOpen(null);
            users.reload(); // the password may have let the person in
          }}
          onLinkSent={() => {
            const sent = getsInvitation(open.user) ? "invited" : "resetSent";
            toast(sent, { email: open.user.email });
            setOpen(null);
            users.reload();
          }}
        />
      )}
      {(open?.action === "reject" || open?.action === "suspend" || open?.action === "delete") && (
        <ConfirmDialog
          key={open.action}
          title={t(`Users.${open.action}Question`)}
          text={t(
            open.action !== "delete" || open.user.can_be_deleted
              ? `Users.${open.action}Text`
              : "Users.deleteUsedText",
            {
              name: fullName(open.user),
            },
          )}
          confirm={t(`Users.${open.action}`)}
          onClose={() => setOpen(null)}
          onConfirm={() => post(open.user, open.action as "reject" | "suspend" | "delete")}
        />
      )}
      {open?.action === "approve" && (
        <ConfirmDialog
          title={t("Users.approveQuestion")}
          text={t("Users.approveText", { name: fullName(open.user), email: open.user.email })}
          confirm={t("Users.approve")}
          onClose={() => setOpen(null)}
          onConfirm={() => post(open.user, "approve")}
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
      className="secondary small"
      aria-label={`${t(action)}: ${name}`}
      onClick={() => onClick(action)}
    >
      {t(action)}
    </button>
  );
}
