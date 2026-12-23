"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { Form, NewPasswordField } from "@/components/form";
import { Link } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";

export default function ResetPasswordPage() {
  const t = useTranslations();
  const [done, setDone] = useState(false);

  return (
    <div className="narrow">
      <h1>{t("Reset.title")}</h1>
      {done ? (
        <>
          <p role="status">{t("Reset.done")}</p>
          <Link href="/login" className="button">
            {t("Nav.login")}
          </Link>
        </>
      ) : (
        <Form
          submit={t("Reset.submit")}
          onSubmit={async ({ password }) => {
            const token = window.location.hash.slice(1) || "-";
            await apiFetch("/auth/password/reset", { method: "POST", body: { token, password } });
            setDone(true);
          }}
        >
          <NewPasswordField label={t("Fields.newPassword")} />
        </Form>
      )}
    </div>
  );
}
