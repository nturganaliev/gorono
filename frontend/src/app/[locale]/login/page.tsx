"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { CheckMail } from "@/components/check-mail";
import { Field, Form } from "@/components/form";
import { Link, useRouter } from "@/i18n/navigation";
import { ApiError, apiFetch } from "@/lib/api";
import type { Session } from "@/lib/types";

export default function LoginPage() {
  const t = useTranslations();
  const { accept } = useAuth();
  const router = useRouter();
  const [unverified, setUnverified] = useState<string | null>(null);
  if (unverified) return <CheckMail email={unverified} path="/auth/resend-verification" />;

  return (
    <div className="narrow">
      <h1>{t("Login.title")}</h1>
      <Form
        submit={t("Login.submit")}
        onSubmit={async (values) => {
          try {
            accept(await apiFetch<Session>("/auth/login", { method: "POST", body: values }));
          } catch (error) {
            if (!(error instanceof ApiError) || error.code !== "email_unverified") throw error;
            setUnverified(values.email ?? "");
            return;
          }
          router.push("/");
        }}
      >
        <Field
          name="email"
          type="email"
          autoComplete="username"
          label={t("Fields.email")}
          required
        />
        <Field
          name="password"
          type="password"
          autoComplete="current-password"
          label={t("Fields.password")}
          required
        />
      </Form>
      <p>
        <Link href="/forgot-password">{t("Login.forgot")}</Link>
      </p>
      <p>
        {t("Login.noAccount")} <Link href="/register">{t("Nav.register")}</Link>
      </p>
    </div>
  );
}
