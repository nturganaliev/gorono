"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { CheckMail } from "@/components/check-mail";
import { Field, Form, NewPasswordField, Select } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { Link } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import { hasSchool, RESPONDENT_ROLES, schoolName, type PublicSchool, type Role } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function RegisterPage() {
  const t = useTranslations();
  const locale = useLocale();
  const schools = useApi<PublicSchool[]>("/schools");
  const [email, setEmail] = useState<string | null>(null);
  const [role, setRole] = useState<Role | null>(null);
  if (email) return <CheckMail email={email} path="/auth/resend-verification" />;

  return (
    <div className="narrow">
      <h1>{t("Register.title")}</h1>
      <p className="lead">{t("Register.lead")}</p>
      {!schools.data && <LoadState error={schools.error} reload={schools.reload} />}
      {schools.data?.length === 0 && <p role="status">{t("Register.noSchools")}</p>}
      {!!schools.data?.length && (
        <Form
          submit={t("Register.submit")}
          onSubmit={async (values) => {
            await apiFetch("/auth/register", { method: "POST", body: { ...values, locale } });
            setEmail(values.email ?? "");
          }}
        >
          <Field
            name="last_name"
            autoComplete="family-name"
            label={t("Fields.lastName")}
            maxLength={100}
            required
          />
          <Field
            name="first_name"
            autoComplete="given-name"
            label={t("Fields.firstName")}
            maxLength={100}
            required
          />
          <Field
            name="middle_name"
            autoComplete="additional-name"
            label={t("Fields.middleName")}
            maxLength={100}
          />
          <Select
            name="role"
            label={t("Fields.role")}
            defaultValue=""
            onChange={(event) => setRole(event.currentTarget.value as Role)}
            required
          >
            <option value="" disabled>
              {t("Fields.choose")}
            </option>
            {RESPONDENT_ROLES.map((role) => (
              <option key={role} value={role}>
                {t(`Roles.${role}`)}
              </option>
            ))}
          </Select>
          {(!role || hasSchool(role)) && (
          <Select name="school_id" label={t("Fields.school")} defaultValue="" required>
            <option value="" disabled>
              {t("Fields.choose")}
            </option>
            {schools.data.map((school) => (
              <option key={school.id} value={school.id}>
                {schoolName(school, locale)}
              </option>
            ))}
          </Select>
          )}
          <Field
            name="email"
            type="email"
            autoComplete="username"
            label={t("Fields.email")}
            required
          />
          <NewPasswordField label={t("Fields.password")} />
        </Form>
      )}
      <p>
        {t("Register.haveAccount")} <Link href="/login">{t("Nav.login")}</Link>
      </p>
    </div>
  );
}
