"use client";

import { useTranslations } from "next-intl";
import { useSignedInUser } from "@/components/auth-provider";

/** Convenience only. The backend checks the role on every admin request. */
export default function AdminLayout({ children }: LayoutProps<"/[locale]/admin">) {
  const t = useTranslations();
  const user = useSignedInUser();
  if (!user) return <p role="status">{t("App.loading")}</p>;
  if (user.status !== "ACTIVE" || user.membership?.role !== "GORONO_ADMIN") {
    return <p role="alert">{t("Errors.forbidden")}</p>;
  }
  return children;
}
