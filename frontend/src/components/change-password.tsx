"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { apiFetch } from "@/lib/api";
import type { Session } from "@/lib/types";
import { useAuth } from "./auth-provider";
import { Field, Form, NewPasswordField } from "./form";
import { SecondStep } from "./second-step";

export function ChangePassword({ onDone }: { onDone?: () => void }) {
  const t = useTranslations();
  const { accept } = useAuth();
  return (
    <Form
      submit={t("Account.changePassword")}
      onSubmit={async (body) => {
        accept(await apiFetch<Session>("/auth/password/change", { method: "POST", body }));
        onDone?.();
      }}
    >
      <Field
        name="current_password"
        type="password"
        autoComplete="current-password"
        label={t("Account.current")}
        maxLength={128}
        required
      />
      <NewPasswordField label={t("Fields.newPassword")} />
    </Form>
  );
}

/** What must be done before anything else. The backend insists on it too. */
export function EntryGate({ children }: { children: ReactNode }) {
  const t = useTranslations("Account");
  const { user } = useAuth();
  if (user?.needs_second_step && !user.must_change_password) return <SecondStep user={user} />;
  if (!user?.must_change_password) return children;
  return (
    <div className="narrow">
      <h1>{t("ownPassword")}</h1>
      <p>{t("ownPasswordText")}</p>
      <ChangePassword />
    </div>
  );
}
