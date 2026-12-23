"use client";

import { useTranslations } from "next-intl";
import { Link, usePathname, useRouter } from "@/i18n/navigation";
import { useAuth } from "./auth-provider";
import { useAction } from "./form";
import { LanguageSwitcher } from "./language-switcher";

export function SiteHeader() {
  const t = useTranslations();
  const { user, logout } = useAuth();
  const { busy, run } = useAction();
  const router = useRouter();
  const pathname = usePathname();
  const isAdmin = user?.status === "ACTIVE" && user.membership?.role === "GORONO_ADMIN";

  return (
    <header>
      <Link href="/" className="brand">
        {t("App.name")}
      </Link>
      {isAdmin && (
        <nav aria-label={t("Nav.label")}>
          {(["surveys", "users", "schools", "audit"] as const).map((section) => (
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
      <LanguageSwitcher />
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
