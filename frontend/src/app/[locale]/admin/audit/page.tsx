"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { LoadState } from "@/components/load-state";
import { Pager } from "@/components/pager";
import { formatDateTime } from "@/lib/format";
import type { AuditEvent, Page, Role } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function AuditPage() {
  const t = useTranslations();
  const locale = useLocale();
  const [cursor, setCursor] = useState<string | null>(null);
  const events = useApi<Page<AuditEvent>>(
    `/admin/audit-events${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`,
  );

  function actionName(event: AuditEvent) {
    const key = `Actions.${event.action.replace(".", "_")}` as Parameters<typeof t.has>[0];
    return t.has(key) ? t(key as "Actions.user_approved") : event.action;
  }

  function roles({ from_role, to_role }: AuditEvent["details"]) {
    if (!from_role || !to_role || from_role === to_role) return null;
    return `${t(`Roles.${from_role as Role}`)} → ${t(`Roles.${to_role as Role}`)}`;
  }

  return (
    <>
      <h1>{t("Audit.title")}</h1>
      {!events.data && <LoadState error={events.error} reload={events.reload} />}
      {events.data?.items.length === 0 && <p role="status">{t("Audit.empty")}</p>}
      {!!events.data?.items.length && (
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
            {events.data.items.map((event) => (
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
                <td>{locale === "ky" ? event.subject_name_ky : event.subject_name_ru}</td>
                <td>{event.actor_name ?? t("Audit.system")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pager cursor={cursor} next={events.data?.next_cursor ?? null} go={setCursor} />
    </>
  );
}
