"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Dialog } from "@/components/dialog";
import { Field, Form, Select } from "@/components/form";
import { useRouter } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import {
  emptyText,
  newSection,
  type AssessmentType,
  type Survey,
  type SurveySettings,
} from "@/lib/survey";
import { SettingsFields } from "./settings-fields";
import { toast } from "@/components/toasts";

export function CreateDialog({ onClose }: { onClose: () => void }) {
  const t = useTranslations();
  const locale = useLocale();
  const router = useRouter();
  const [type, setType] = useState<AssessmentType>("SURVEY");
  const isTest = type === "TEST";
  const [settings, setSettings] = useState<SurveySettings>({
    code: "",
    kind: "PERIODIC",
    anonymity_mode: "IDENTIFIED",
    category_id: null,
  });

  return (
    <Dialog title={t("Surveys.add")} onClose={onClose}>
      <Form
        submit={t("Surveys.create")}
        onSubmit={async ({ title = "" }) => {
          const survey = await apiFetch<Survey>("/admin/surveys", {
            method: "POST",
            body: {
              ...settings,
              ...(isTest && { anonymity_mode: "IDENTIFIED", category_id: null }),
              assessment_type: type,
              content: {
                languages: [locale],
                title: { ...emptyText(), [locale]: title },
                sections: [newSection()],
              },
            },
          });
          toast("surveyCreated");
          router.push(`/admin/surveys/${survey.id}`);
        }}
        actions={
          <button type="button" className="secondary" onClick={onClose}>
            {t("Common.cancel")}
          </button>
        }
      >
        <Select
          label={t("AssessmentType.label")}
          hint={t(isTest ? "AssessmentType.testHint" : "AssessmentType.surveyHint")}
          value={type}
          onChange={(event) => setType(event.currentTarget.value as AssessmentType)}
        >
          {(["SURVEY", "TEST"] as const).map((value) => (
            <option key={value} value={value}>
              {t(`AssessmentType.${value}`)}
            </option>
          ))}
        </Select>
        <Field name="title" label={t("Surveys.name")} maxLength={1000} required />
        <SettingsFields
          value={isTest ? { ...settings, anonymity_mode: "IDENTIFIED" } : settings}
          onChange={setSettings}
          isTest={isTest}
        />
      </Form>
    </Dialog>
  );
}
