"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { Link, usePathname, useRouter } from "@/i18n/navigation";
import { useAuth } from "./auth-provider";
import { useAction } from "./form";
import { Icon, type IconName } from "./icon";
import { LanguageSwitcher } from "./language-switcher";
import { NotificationsLink } from "./notifications-link";

export function SiteHeader() {
  const t = useTranslations();
  const { user, logout } = useAuth();
  const { busy, run } = useAction();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const pathname = usePathname();
  const role = user?.status === "ACTIVE" ? user.membership?.role : undefined;
  const name = user && `${user.last_name} ${user.first_name}`;
  const isAdmin = role === "GORONO_ADMIN";

  const link = (
    href: string,
    icon: IconName,
    text: string,
    current = pathname.startsWith(href),
  ) => (
    <Link key={href} href={href} aria-current={current ? "page" : undefined}>
      <Icon name={icon} />
      {text}
    </Link>
  );

  return (
    // On a phone, the sections and settings wait behind the button.
    // Any link in the menu closes it.
    <header
      data-open={open}
      onClick={(event) => {
        if ((event.target as Element).closest("a")) setOpen(false);
      }}
    >
      <Link href="/" className="brand">
        {t("App.name")}
      </Link>
      {user && (
        <button type="button" className="menu" aria-expanded={open} onClick={() => setOpen(!open)}>
          <Icon name={open ? "close" : "menu"} />
          {t("Nav.menu")}
        </button>
      )}
      <div className="tools" data-folds={!!user}>
        <LanguageSwitcher />
        {user && (
          <Link
            href="/account"
            className="own"
            title={user.email}
            aria-label={`${t("Nav.account")}: ${name}`}
            aria-current={pathname.startsWith("/account") ? "page" : undefined}
          >
            <Icon name="account" />
            <span>{name}</span>
          </Link>
        )}
        {user && (
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              run(async () => {
                await logout();
                setOpen(false);
                router.push("/");
              })
            }
          >
            {t("Nav.logout")}
          </button>
        )}
      </div>
      {user && (
        <nav className="sections" aria-label={t("Nav.label")} data-folds>
          {link(
            "/",
            role && !isAdmin ? "surveys" : "overview",
            t(isAdmin ? "Nav.overview" : role ? "Nav.mine" : "Nav.home"),
            pathname === "/",
          )}
          {isAdmin &&
            (["surveys", "results", "users", "schools", "audit", "settings"] as const).map(
              (section) => link(`/admin/${section}`, section, t(`Nav.${section}`)),
            )}
          {(role === "SCHOOL_DIRECTOR" || role === "SCHOOL_DEPUTY") &&
            link("/school", "schools", t("Nav.school"))}
          {link("/map", "map", t("Nav.map"))}
          {role && !isAdmin && <NotificationsLink />}
        </nav>
      )}
    </header>
  );
}
