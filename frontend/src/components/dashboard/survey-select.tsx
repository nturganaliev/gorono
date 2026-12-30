"use client";

import { useLocale, useTranslations } from "next-intl";
import { Select } from "@/components/form";
import type { SurveyChoice } from "@/lib/dashboards";
import { formatDate } from "@/lib/format";
import { anyText } from "@/lib/survey";

type Props = { surveys: SurveyChoice[]; value: string; onChange: (id: string) => void };

/** The same survey can be given out many times, so the date stands next to the name. */
export function SurveySelect({ surveys, value, onChange }: Props) {
  const t = useTranslations();
  const locale = useLocale();
  return (
    <Select
      label={t("Results.survey")}
      value={value}
      onChange={(event) => onChange(event.currentTarget.value)}
    >
      {surveys.map((survey) => (
        <option key={survey.id} value={survey.id}>
          {anyText(survey.title, locale)} ({formatDate(survey.opens_at)}
          {survey.status !== "ACTIVE" &&
            `, ${t(`AssignmentStatus.${survey.status}`).toLowerCase()}`}
          )
        </option>
      ))}
    </Select>
  );
}
