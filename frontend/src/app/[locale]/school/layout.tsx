"use client";

import { useTranslations } from "next-intl";
import { Forbidden } from "@/components/auth-links";
import { useSignedInUser } from "@/components/auth-provider";

/** Convenience only. The backend checks the role and school on every request. */
export default function SchoolLayout({ children }: LayoutProps<"/[locale]/school">) {
  const t = useTranslations();
  const user = useSignedInUser();
  if (!user) return <p role="status">{t("App.loading")}</p>;
  const role = user.membership?.role;
  if (user.status !== "ACTIVE" || (role !== "SCHOOL_DIRECTOR" && role !== "SCHOOL_DEPUTY")) {
    return <Forbidden />;
  }
  return children;
}
