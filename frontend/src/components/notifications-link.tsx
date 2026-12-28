"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { Link, usePathname } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import { Icon } from "./icon";

const PATH = "/notifications";

/** Counts again on every page change. Opening the list marks everything read. */
export function NotificationsLink() {
  const t = useTranslations("Nav");
  const pathname = usePathname();
  const [unread, setUnread] = useState(0);
  const isOpen = pathname === PATH;

  useEffect(() => {
    let active = true;
    // Only a hint: without it the page still works, so a failure is not shown.
    apiFetch<number>(`${PATH}/unread`).then(
      (count) => active && setUnread(count),
      () => {},
    );
    return () => {
      active = false;
    };
  }, [pathname]);

  const shown = isOpen ? 0 : unread;
  return (
    <Link
      href={PATH}
      aria-current={isOpen ? "page" : undefined}
      aria-label={shown ? t("unread", { count: shown }) : undefined}
    >
      <Icon name="notifications" />
      {t("notifications")}
      {shown > 0 && <span className="badge">{shown}</span>}
    </Link>
  );
}
