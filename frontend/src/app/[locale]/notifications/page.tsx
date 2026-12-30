"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect } from "react";
import { useSignedInUser } from "@/components/auth-provider";
import { LoadState } from "@/components/load-state";
import { Link } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import type { Notification } from "@/lib/progress";
import { anyText } from "@/lib/survey";
import { useApi } from "@/lib/use-api";

export default function NotificationsPage() {
  const t = useTranslations();
  const user = useSignedInUser();
  if (!user) return <p role="status">{t("App.loading")}</p>;
  return (
    <>
      <h1>{t("Notifications.title")}</h1>
      <Notifications />
    </>
  );
}

function Notifications() {
  const t = useTranslations("Notifications");
  const locale = useLocale();
  const { data, error, reload } = useApi<Notification[]>("/notifications");
  const hasNew = data?.some((item) => !item.is_read);

  useEffect(() => {
    // The list on screen keeps its "new" marks. If this fails, they stay unread for next time.
    if (hasNew) apiFetch("/notifications/read", { method: "POST" }).catch(() => {});
  }, [hasNew]);

  if (!data) return <LoadState error={error} reload={reload} />;
  if (data.length === 0)
    return (
      <p role="status" className="empty">
        {t("empty")}
      </p>
    );
  return (
    <ul className="cards">
      {data.map((item) => (
        <li key={item.id}>
          <Link href={`/assignments/${item.assignment_id}`}>
            {t(item.type, { title: anyText(item.title, locale) })}
          </Link>
          <br />
          {formatDateTime(item.created_at)}
          {!item.is_read && <strong> · {t("new")}</strong>}
        </li>
      ))}
    </ul>
  );
}
