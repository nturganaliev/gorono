"use client";

import { useLocale, useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { RESPONDENT_ROLES, schoolName, type School } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { Select } from "../form";

type Props = { onChange: (values: Record<string, string>) => void; children?: ReactNode };

/** School and role, as they were when the survey was assigned. */
export function AudienceFilter({ onChange, children }: Props) {
  const t = useTranslations();
  const locale = useLocale();
  const { data: schools } = useApi<School[]>("/admin/schools");
  return (
    <form
      className="filters"
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        const values: Record<string, string> = {};
        new FormData(event.currentTarget).forEach((value, key) => (values[key] = String(value)));
        onChange(values);
      }}
    >
      <Select name="school_id" label={t("Fields.school")} defaultValue="">
        <option value="">{t("Results.anySchool")}</option>
        {schools?.map((school) => (
          <option key={school.id} value={school.id}>
            {schoolName(school, locale)}
          </option>
        ))}
      </Select>
      <Select name="role" label={t("Fields.role")} defaultValue="">
        <option value="">{t("Results.anyRole")}</option>
        {RESPONDENT_ROLES.map((role) => (
          <option key={role} value={role}>
            {t(`Roles.${role}`)}
          </option>
        ))}
      </Select>
      {children}
      <button type="submit">{t("Results.apply")}</button>
    </form>
  );
}
