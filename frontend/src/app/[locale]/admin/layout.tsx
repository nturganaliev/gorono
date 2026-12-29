"use client";

import { useTranslations } from "next-intl";
import { useSignedInUser } from "@/components/auth-provider";
import { Forbidden } from "@/components/auth-links";

/** Convenience only. The backend checks the role on every admin request. */
export default function AdminLayout({ children }: LayoutProps<"/[locale]/admin">) {
  const t = useTranslations();
  const user = useSignedInUser();
  if (!user) return <p role="status">{t("App.loading")}</p>;
  if (user.status !== "ACTIVE" || user.membership?.role !== "GORONO_ADMIN") {
    return <Forbidden />;
  }
  return children;
}
