"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { Link, usePathname } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import type { Page } from "@/lib/types";
import { Icon } from "./icon";

const PATH = "/notifications";
const WAITING = "/admin/users?status=PENDING_APPROVAL";

/**
 * The bell. Staff see their unread notifications, administrators the people who wait for approval.
 * Counts again on every page change. Opening the notifications marks them read.
 */
export function NotificationsLink({ isAdmin }: { isAdmin: boolean }) {
  const t = useTranslations("Nav");
  const pathname = usePathname();
  const [unread, setUnread] = useState(0);
  const isOpen = !isAdmin && pathname === PATH;

  useEffect(() => {
    let active = true;
    // Only a hint: without it the page still works, so a failure is not shown.
    const count = isAdmin
      ? apiFetch<Page<unknown>>(`${WAITING}&limit=1`).then((page) => page.total)
      : apiFetch<number>(`${PATH}/unread`);
    count.then(
      (count) => active && setUnread(count),
      () => {},
    );
    return () => {
      active = false;
    };
  }, [pathname, isAdmin]);

  const shown = isOpen ? 0 : unread;
  const label = isAdmin
    ? t("waiting", { count: shown })
    : shown
      ? t("unread", { count: shown })
      : t("notifications");
  return (
    <Link
      href={isAdmin ? WAITING : PATH}
      className="bell"
      aria-current={isOpen ? "page" : undefined}
      aria-label={label}
      title={label}
    >
      <Icon name="notifications" />
      {shown > 0 && <span className="badge">{shown}</span>}
    </Link>
  );
}
