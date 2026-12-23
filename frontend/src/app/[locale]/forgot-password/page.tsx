"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { CheckMail } from "@/components/check-mail";
import { Field, Form } from "@/components/form";
import { apiFetch } from "@/lib/api";

const PATH = "/auth/password/forgot";

export default function ForgotPasswordPage() {
  const t = useTranslations();
  const [email, setEmail] = useState<string | null>(null);
  if (email) return <CheckMail email={email} path={PATH} />;

  return (
    <div className="narrow">
      <h1>{t("Forgot.title")}</h1>
      <p className="lead">{t("Forgot.lead")}</p>
      <Form
        submit={t("Forgot.submit")}
        onSubmit={async (values) => {
          await apiFetch(PATH, { method: "POST", body: values });
          setEmail(values.email ?? "");
        }}
      >
        <Field
          name="email"
          type="email"
          autoComplete="username"
          label={t("Fields.email")}
          required
        />
      </Form>
    </div>
  );
}
