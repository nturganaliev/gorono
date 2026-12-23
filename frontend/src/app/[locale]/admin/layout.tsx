"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";
import { useAuth } from "@/components/auth-provider";
import { useRouter } from "@/i18n/navigation";

/** Convenience only. The backend checks the role on every admin request. */
export default function AdminLayout({ children }: LayoutProps<"/[locale]/admin">) {
  const t = useTranslations();
  const { user } = useAuth();
  const router = useRouter();
  const signedOut = user === null;

  useEffect(() => {
    if (signedOut) router.replace("/login");
  }, [signedOut, router]);

  if (!user) return <p role="status">{t("App.loading")}</p>;
  if (user.status !== "ACTIVE" || user.membership?.role !== "GORONO_ADMIN") {
    return <p role="alert">{t("Errors.forbidden")}</p>;
  }
  return children;
}
