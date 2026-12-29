"use client";

import { useTranslations } from "next-intl";
import { useAuth } from "@/components/auth-provider";
import { HomeLink } from "@/components/auth-links";
import { Field, Form } from "@/components/form";
import { useRouter } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import type { Session } from "@/lib/types";

export default function VerifyEmailPage() {
  const t = useTranslations();
  const { accept } = useAuth();
  const router = useRouter();

  return (
    <div className="narrow">
      <h1>{t("Verify.title")}</h1>
      <p className="lead">{t("Verify.lead")}</p>
      <Form
        submit={t("Verify.submit")}
        onSubmit={async ({ password }) => {
          // "-" keeps a link without a token a normal "invalid link" answer.
          const token = window.location.hash.slice(1) || "-";
          accept(
            await apiFetch<Session>("/auth/verify-email", {
              method: "POST",
              body: { token, password },
            }),
          );
          router.replace("/");
        }}
      >
        <Field
          name="password"
          type="password"
          autoComplete="current-password"
          label={t("Fields.password")}
          required
        />
      </Form>
      <HomeLink />
    </div>
  );
}
