"use client";

import { useLocale, useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";
import { routing } from "@/i18n/routing";

// Each language is named in itself, so these are not translated.
const NAMES = { ru: "Русский", ky: "Кыргызча" };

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
          {NAMES[locale]}
        </Link>
      ))}
    </nav>
  );
}
