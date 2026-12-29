"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { Link, usePathname, useRouter } from "@/i18n/navigation";
import type { User } from "@/lib/types";
import { useAuth } from "./auth-provider";
import { useAction } from "./form";
import { Icon, type IconName } from "./icon";
import { LanguageSwitcher } from "./language-switcher";
import { Logo } from "./logo";
import { Menu } from "./menu";
import { NotificationsLink } from "./notifications-link";

type Item = { href: string; text: string };
/** The first page of a section opens with the section itself. */
type Section = Item & { icon: IconName; pages?: Item[] };

/** The bar on top and, for signed-in people, the menu on the left. */
export function SiteHeader() {
  const t = useTranslations();
  const { user, logout } = useAuth();
  const { busy, run } = useAction();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const role = user?.status === "ACTIVE" ? user.membership?.role : undefined;

  const signOut = (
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
      <Icon name="logout" />
      {t("Nav.logout")}
    </button>
  );

  return (
    <>
      <header>
        {user && (
          <button
            type="button"
            className="menu"
            aria-expanded={open}
            aria-label={t("Nav.menu")}
            onClick={() => setOpen(!open)}
          >
            <Icon name={open ? "close" : "menu"} />
          </button>
        )}
        <Link href="/" className="brand" data-folds={!!user}>
          <Logo />
          {t("App.short")}
        </Link>
        <div className="tools">
          <LanguageSwitcher />
          {role && <NotificationsLink isAdmin={role === "GORONO_ADMIN"} />}
          {user && (
            <Menu
              label={t("Nav.account")}
              className="own"
              button={
                <>
                  <span className="avatar">{`${user.first_name[0]}${user.last_name[0]}`}</span>
                  <Icon name="chevron" />
                </>
              }
            >
              <p>
                <strong>{`${user.last_name} ${user.first_name}`}</strong>
                <br />
                {user.email}
              </p>
              <Link href="/account">
                <Icon name="account" />
                {t("Nav.account")}
              </Link>
              {signOut}
            </Menu>
          )}
        </div>
      </header>
      {user && (
        // On a phone the menu waits behind the button. Any link in it closes it.
        <aside
          className="side"
          data-open={open}
          onClick={(event) => {
            const target = event.target as Element;
            if (target === event.currentTarget || target.closest("a")) setOpen(false);
          }}
        >
          <div>
            <Link href="/" className="side-brand">
              <Logo />
              <strong>{t("App.short")}</strong>
              <small>{t("App.place")}</small>
            </Link>
            <Sections role={role} />
            <div className="side-own">
              <Link href="/account">
                <Icon name="account" />
                <span>
                  {`${user.last_name} ${user.first_name}`}
                  {role && <small>{t(`Roles.${role}`)}</small>}
                </span>
              </Link>
              {signOut}
            </div>
          </div>
        </aside>
      )}
    </>
  );
}

function Sections({ role }: { role: NonNullable<User["membership"]>["role"] | undefined }) {
  const t = useTranslations("Nav");
  const pathname = usePathname();
  const map = { href: "/map", text: t("map") };
  const sections: Section[] =
    role === "GORONO_ADMIN"
      ? [
          { href: "/", icon: "overview", text: t("home") },
          {
            href: "/admin/surveys",
            icon: "surveys",
            text: t("surveys"),
            pages: [
              { href: "/admin/surveys", text: t("allSurveys") },
              { href: "/admin/results", text: t("results") },
            ],
          },
          {
            href: "/admin/users",
            icon: "users",
            text: t("users"),
            pages: [
              { href: "/admin/users", text: t("allUsers") },
              { href: "/admin/users/import", text: t("import") },
            ],
          },
          {
            href: "/admin/schools",
            icon: "schools",
            text: t("schools"),
            pages: [{ href: "/admin/schools", text: t("allSchools") }, map],
          },
          {
            href: "/admin/settings",
            icon: "settings",
            text: t("settings"),
            pages: [
              { href: "/admin/settings", text: t("signIn") },
              { href: "/admin/settings/texts", text: t("texts") },
              { href: "/admin/audit", text: t("audit") },
            ],
          },
        ]
      : [
          {
            href: "/",
            icon: role ? "surveys" : "overview",
            text: t(role ? "mine" : "home"),
          },
          ...(role === "SCHOOL_DIRECTOR" || role === "SCHOOL_DEPUTY"
            ? [{ href: "/school", icon: "schools" as const, text: t("school") }]
            : []),
          { ...map, icon: "map" },
        ];

  const holds = (href: string) =>
    pathname === href || (href !== "/" && pathname.startsWith(`${href}/`));
  /** The deepest page that holds this one. */
  const current = sections
    .flatMap((section) => section.pages ?? [section])
    .filter((page) => holds(page.href))
    .sort((a, b) => b.href.length - a.href.length)[0]?.href;

  return (
    <nav className="sections" aria-label={t("label")}>
      {sections.map(({ href, icon, text, pages }) => {
        const inside = pages ? pages.some((page) => page.href === current) : href === current;
        return (
          <div key={href}>
            <Link
              href={href}
              data-current={inside}
              aria-current={inside && !pages ? "page" : undefined}
            >
              <Icon name={icon} />
              <span>{text}</span>
              {pages && <Icon name="chevron" />}
            </Link>
            {inside &&
              pages?.map((page) => (
                <Link
                  key={page.href}
                  href={page.href}
                  className="sub"
                  aria-current={page.href === current ? "page" : undefined}
                >
                  {page.text}
                </Link>
              ))}
          </div>
        );
      })}
    </nav>
  );
}
