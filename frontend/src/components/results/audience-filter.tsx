"use client";

import { useTranslations } from "next-intl";
import { useState, type ReactNode } from "react";
import { RESPONDENT_ROLES, type School } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { Select } from "../form";
import { SchoolFilter } from "../place-select";

type Props = { onChange: (values: Record<string, string>) => void; children?: ReactNode };

/** Place, school and role, as they were when the survey was assigned. */
export function AudienceFilter({ onChange, children }: Props) {
  const t = useTranslations();
  const { data: schools } = useApi<School[]>("/admin/schools");
  const [chosen, setChosen] = useState({ place_id: "", school_id: "" });
  return (
    <form
      className="filters"
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        const values: Record<string, string> = { ...chosen };
        new FormData(event.currentTarget).forEach((value, key) => (values[key] = String(value)));
        onChange(values);
      }}
    >
      <SchoolFilter
        schools={schools ?? []}
        place={chosen.place_id}
        school={chosen.school_id}
        onChange={setChosen}
      />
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
