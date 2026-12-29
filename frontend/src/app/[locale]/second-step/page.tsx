"use client";

import { useTranslations } from "next-intl";
import { Forbidden } from "@/components/auth-links";
import { useSignedInUser } from "@/components/auth-provider";
import { SecondStep } from "@/components/second-step";
import { useRouter } from "@/i18n/navigation";

export default function SecondStepPage() {
  const t = useTranslations();
  const user = useSignedInUser();
  const router = useRouter();
  if (!user) return <p role="status">{t("App.loading")}</p>;
  if (user.status !== "ACTIVE" || user.membership?.role !== "GORONO_ADMIN") {
    return <Forbidden />;
  }
  return <SecondStep user={user} onDone={() => router.push("/")} />;
}
