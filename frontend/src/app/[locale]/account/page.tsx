"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { useAuth, useSignedInUser } from "@/components/auth-provider";
import { Field, Form, NewPasswordField, Select } from "@/components/form";
import { Link, useRouter } from "@/i18n/navigation";
import { LANGUAGE_NAMES, routing } from "@/i18n/routing";
import { apiFetch } from "@/lib/api";
import { fullName, schoolName, type Session, type User } from "@/lib/types";

export default function AccountPage() {
  const t = useTranslations();
  const locale = useLocale();
  const user = useSignedInUser();
  if (!user) return <p role="status">{t("App.loading")}</p>;
  const { membership } = user;
  return (
    <>
      <h1>{t("Account.title")}</h1>
      <dl>
        <dt>{t("Users.name")}</dt>
        <dd>{fullName(user)}</dd>
        <dt>{t("Fields.email")}</dt>
        <dd>{user.email}</dd>
        {membership && (
          <>
            <dt>{t("Fields.role")}</dt>
            <dd>{t(`Roles.${membership.role}`)}</dd>
          </>
        )}
        {membership?.school && (
          <>
            <dt>{t("Fields.school")}</dt>
            <dd>{schoolName(membership.school, locale)}</dd>
          </>
        )}
      </dl>
      {membership?.role === "GORONO_ADMIN" && user.status === "ACTIVE" ? (
        <Link href="/second-step">{t("SecondStep.replace")}</Link>
      ) : (
        <p>{t("Account.changeNote")}</p>
      )}
      <Language user={user} />
      <Password />
    </>
  );
}

function Language({ user }: { user: User }) {
  const t = useTranslations();
  const { update } = useAuth();
  const router = useRouter();
  return (
    <section className="status narrow">
      <h2>{t("Account.language")}</h2>
      <p>{t("Account.languageText")}</p>
      <Form
        submit={t("Common.save")}
        onSubmit={async ({ locale }) => {
          const saved = await apiFetch<User>("/auth/me/language", {
            method: "PUT",
            body: { locale },
          });
          update(saved);
          router.replace("/account", { locale: saved.preferred_locale });
        }}
      >
        <Select
          name="locale"
          label={t("Account.languageLabel")}
          defaultValue={user.preferred_locale}
        >
          {routing.locales.map((value) => (
            <option key={value} value={value}>
              {LANGUAGE_NAMES[value]}
            </option>
          ))}
        </Select>
      </Form>
    </section>
  );
}

function Password() {
  const t = useTranslations();
  const { accept } = useAuth();
  const [changes, setChanges] = useState(0);
  return (
    <section className="status narrow">
      <h2>{t("Account.password")}</h2>
      <p>{t("Account.passwordText")}</p>
      {changes > 0 && <p role="status">{t("Account.passwordChanged")}</p>}
      {/* The key empties the fields after a change. */}
      <Form
        key={changes}
        submit={t("Account.changePassword")}
        onSubmit={async (body) => {
          accept(await apiFetch<Session>("/auth/password/change", { method: "POST", body }));
          setChanges(changes + 1);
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
    </section>
  );
}
