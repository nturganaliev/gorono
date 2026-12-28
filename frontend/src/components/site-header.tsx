"use client";

import { useTranslations } from "next-intl";
import { Link, usePathname, useRouter } from "@/i18n/navigation";
import { useAuth } from "./auth-provider";
import { useAction } from "./form";
import { LanguageSwitcher } from "./language-switcher";
import { NotificationsLink } from "./notifications-link";

export function SiteHeader() {
  const t = useTranslations();
  const { user, logout } = useAuth();
  const { busy, run } = useAction();
  const router = useRouter();
  const pathname = usePathname();
  const role = user?.status === "ACTIVE" ? user.membership?.role : undefined;
  const isAdmin = role === "GORONO_ADMIN";

  return (
    <header>
      <Link href="/" className="brand">
        {t("App.name")}
      </Link>
      {isAdmin && (
        <nav aria-label={t("Nav.label")}>
          <Link href="/" aria-current={pathname === "/" ? "page" : undefined}>
            {t("Nav.overview")}
          </Link>
          {(["surveys", "results", "users", "schools", "audit"] as const).map((section) => (
            <Link
              key={section}
              href={`/admin/${section}`}
              aria-current={pathname.startsWith(`/admin/${section}`) ? "page" : undefined}
            >
              {t(`Nav.${section}`)}
            </Link>
          ))}
        </nav>
      )}
      {role && !isAdmin && (
        <nav aria-label={t("Nav.label")}>
          {(role === "SCHOOL_DIRECTOR" || role === "SCHOOL_DEPUTY") && (
            <Link href="/school" aria-current={pathname.startsWith("/school") ? "page" : undefined}>
              {t("Nav.school")}
            </Link>
          )}
          <NotificationsLink />
        </nav>
      )}
      <LanguageSwitcher />
      {user && (
        <Link href="/account" aria-current={pathname === "/account" ? "page" : undefined}>
          {t("Nav.account")}
        </Link>
      )}
      {user && (
        <button
          type="button"
          className="secondary"
          disabled={busy}
          onClick={() =>
            run(async () => {
              await logout();
              router.push("/login");
            })
          }
        >
          {t("Nav.logout")}
        </button>
      )}
    </header>
  );
}
