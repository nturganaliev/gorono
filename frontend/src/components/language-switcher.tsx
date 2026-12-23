"use client";

import { useLocale, useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";
import { LANGUAGE_NAMES, routing } from "@/i18n/routing";

export function LanguageSwitcher() {
  const t = useTranslations("Language");
  const current = useLocale();
  const pathname = usePathname();

  return (
    <nav className="languages" aria-label={t("label")}>
      {routing.locales.map((locale) => (
        <Link
          key={locale}
          href={pathname}
          locale={locale}
          lang={locale}
          aria-current={locale === current ? "true" : undefined}
          onClick={(event) => {
            // Email links carry their token after "#", which Link would drop.
            if (!window.location.hash) return;
            event.preventDefault();
            window.location.assign(event.currentTarget.href + window.location.hash);
          }}
        >
          {LANGUAGE_NAMES[locale]}
        </Link>
      ))}
    </nav>
  );
}
