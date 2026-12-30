"use client";

import { useTranslations } from "next-intl";
import type { SurveySettings } from "@/lib/survey";
import { Field, Select } from "../form";
import { CategorySelect } from "./category-select";

type Props = {
  value: SurveySettings;
  onChange: (value: SurveySettings) => void;
  /** A test always has names and never a category. */
  isTest: boolean;
};

export function SettingsFields({ value, onChange, isTest }: Props) {
  const t = useTranslations();
  return (
    <>
      {!isTest && (
        <CategorySelect
          value={value.category_id}
          onChange={(category_id) => onChange({ ...value, category_id })}
        />
      )}
      <Field
        label={t("Surveys.code")}
        value={value.code}
        maxLength={32}
        required
        onChange={(event) => onChange({ ...value, code: event.currentTarget.value })}
      />
      <Select
        label={t("Editor.kind")}
        value={value.kind}
        onChange={(event) =>
          onChange({ ...value, kind: event.currentTarget.value as SurveySettings["kind"] })
        }
      >
        {(["PERIODIC", "PERMANENT"] as const).map((kind) => (
          <option key={kind} value={kind}>
            {t(`SurveyKind.${kind}`)}
          </option>
        ))}
      </Select>
      {!isTest && (
        <Select
          label={t("Editor.anonymity")}
          value={value.anonymity_mode}
          onChange={(event) =>
            onChange({
              ...value,
              anonymity_mode: event.currentTarget.value as SurveySettings["anonymity_mode"],
            })
          }
        >
          {(["IDENTIFIED", "ANONYMOUS"] as const).map((mode) => (
            <option key={mode} value={mode}>
              {t(`Anonymity.${mode}`)}
            </option>
          ))}
        </Select>
      )}
      {value.anonymity_mode === "ANONYMOUS" && <p>{t("Editor.anonymousHint")}</p>}
    </>
  );
}
