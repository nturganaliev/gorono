"use client";

import { useLocale, useTranslations } from "next-intl";
import { LoadState } from "@/components/load-state";
import { Pager } from "@/components/pager";
import { formatDateTime } from "@/lib/format";
import { usePage } from "@/lib/paging";
import type { AuditEvent, Page, Role } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function AuditPage() {
  const t = useTranslations();
  const locale = useLocale();
  const pages = usePage();
  const events = useApi<Page<AuditEvent>>(
    `/admin/audit-events?page=${pages.page}&limit=${pages.size}`,
  );

  const list = events.latest;

  function actionName(event: AuditEvent) {
    const key = `Actions.${event.action.replace(".", "_")}` as Parameters<typeof t.has>[0];
    return t.has(key) ? t(key as "Actions.user_approved") : event.action;
  }

  /** The text itself says more than who changed it. */
  function changedText({ details }: AuditEvent) {
    const key = String(details.key) as Parameters<typeof t.has>[0];
    if (key.startsWith("Mail.")) return t("Texts.letter");
    return t.has(key) ? `«${t.raw(key)}»` : null;
  }

  function roles({ from_role, to_role }: AuditEvent["details"]) {
    if (!from_role || !to_role || from_role === to_role) return null;
    return `${t(`Roles.${from_role as Role}`)} → ${t(`Roles.${to_role as Role}`)}`;
  }

  return (
    <>
      <h1>{t("Audit.title")}</h1>
      {!list && <LoadState error={events.error} reload={events.reload} />}
      {list?.items.length === 0 && (
        <p role="status" className="empty">
          {t("Audit.empty")}
        </p>
      )}
      {!!list?.items.length && (
        <table>
          <thead>
            <tr>
              <th scope="col">{t("Audit.date")}</th>
              <th scope="col">{t("Audit.action")}</th>
              <th scope="col">{t("Audit.subject")}</th>
              <th scope="col">{t("Audit.actor")}</th>
            </tr>
          </thead>
          <tbody>
            {list.items.map((event) => (
              <tr key={event.id}>
                <td>{formatDateTime(event.created_at)}</td>
                <td>
                  {actionName(event)}
                  {roles(event.details) && (
                    <>
                      <br />
                      {roles(event.details)}
                    </>
                  )}
                </td>
                <td data-label={t("Audit.subject")}>
                  {(event.action === "site.text_changed" ? changedText(event) : null) ??
                    (locale === "ky" ? event.subject_name_ky : event.subject_name_ru) ??
                    // What was deleted has no name any more; a survey left its code.
                    ((event.details.code ??
                      event.details[locale === "ky" ? "name_ky" : "name_ru"]) as
                      string | undefined) ??
                    (event.action.startsWith("user.")
                      ? t("Audit.deletedUser")
                      : event.action.startsWith("assignment.")
                        ? t("Audit.deletedAssignment")
                        : "")}
                </td>
                <td data-label={t("Audit.actor")}>{event.actor_name ?? t("Audit.system")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {list && <Pager {...pages} page={list.page} total={list.total} />}
    </>
  );
}
