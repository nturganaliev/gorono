"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { HomeLink } from "@/components/auth-links";
import { useLeaveWhenSignedIn } from "@/components/auth-provider";
import { Field, Form, NewPasswordField, Select } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { SchoolPicker } from "@/components/place-select";
import { Link, useRouter } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import { hasSchool, RESPONDENT_ROLES, type SchoolChoice, type Role } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { Message } from "@/components/message";

export default function RegisterPage() {
  const t = useTranslations();
  const locale = useLocale();
  const schools = useApi<SchoolChoice[]>("/schools");
  const router = useRouter();
  useLeaveWhenSignedIn();
  const [role, setRole] = useState<Role | null>(null);

  return (
    <div className="narrow">
      <h1>{t("Register.title")}</h1>
      <p className="lead">{t("Register.lead")}</p>
      {!schools.data && <LoadState error={schools.error} reload={schools.reload} />}
      {schools.data?.length === 0 && <Message tone="warn">{t("Register.noSchools")}</Message>}
      {!!schools.data?.length && (
        <Form
          submit={t("Register.submit")}
          onSubmit={async (values) => {
            await apiFetch("/auth/register", { method: "POST", body: { ...values, locale } });
            // Without the email: an address does not belong in a link.
            router.push("/login?after=register");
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
          {(!role || hasSchool(role)) && <SchoolPicker schools={schools.data} />}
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
      <HomeLink />
    </div>
  );
}
