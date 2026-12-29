"use client";

import { useTranslations } from "next-intl";
import { HomeLink } from "@/components/auth-links";
import { Form, NewPasswordField } from "@/components/form";
import { useRouter } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";

export default function ResetPasswordPage() {
  const t = useTranslations();
  const router = useRouter();

  return (
    <div className="narrow">
      <h1>{t("Reset.title")}</h1>
      <Form
        submit={t("Reset.submit")}
        onSubmit={async ({ password }) => {
          const token = window.location.hash.slice(1) || "-";
          await apiFetch("/auth/password/reset", { method: "POST", body: { token, password } });
          router.replace("/login?after=reset");
        }}
      >
        <NewPasswordField label={t("Fields.newPassword")} />
      </Form>
      <HomeLink />
    </div>
  );
}
