"use client";

import { useTranslations } from "next-intl";
import { useSignedInUser } from "@/components/auth-provider";
import { SecondStep } from "@/components/second-step";

/** Convenience only. The backend checks the role on every admin request. */
export default function AdminLayout({ children }: LayoutProps<"/[locale]/admin">) {
  const t = useTranslations();
  const user = useSignedInUser();
  if (!user) return <p role="status">{t("App.loading")}</p>;
  if (user.status !== "ACTIVE" || user.membership?.role !== "GORONO_ADMIN") {
    return <p role="alert">{t("Errors.forbidden")}</p>;
  }
  if (!user.mfa_enabled) return <SecondStep user={user} />;
  return children;
}
