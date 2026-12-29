"use client";

import { useTranslations } from "next-intl";
import { HomeLink } from "@/components/auth-links";

/** Instead of the blank English page of Next.js when a page breaks. The menu stays. */
export default function ErrorPage() {
  const t = useTranslations("PageError");
  return (
    <div role="alert">
      <h1>{t("title")}</h1>
      <p>{t("text")}</p>
      <button type="button" onClick={() => window.location.reload()}>
        {t("reload")}
      </button>
      <HomeLink />
    </div>
  );
}
