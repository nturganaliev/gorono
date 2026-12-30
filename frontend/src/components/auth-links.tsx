"use client";

import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { Message } from "@/components/message";

/** The way out of the pages that have no menu yet. */
export function HomeLink() {
  const t = useTranslations("NotFound");
  return (
    <p>
      <Link href="/">{t("home")}</Link>
    </p>
  );
}

export function Forbidden() {
  const t = useTranslations("Errors");
  return (
    <>
      <Message tone="warn">{t("no_page")}</Message>
      <HomeLink />
    </>
  );
}
