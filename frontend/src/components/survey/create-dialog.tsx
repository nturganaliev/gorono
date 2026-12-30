"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Dialog } from "@/components/dialog";
import { Field, Form } from "@/components/form";
import { useRouter } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import { emptyText, newSection, type Survey, type SurveySettings } from "@/lib/survey";
import { SettingsFields } from "./settings-fields";
import { toast } from "@/components/toasts";

export function CreateDialog({ onClose }: { onClose: () => void }) {
  const t = useTranslations();
  const locale = useLocale();
  const router = useRouter();
  const [settings, setSettings] = useState<SurveySettings>({
    code: "",
    kind: "PERIODIC",
    anonymity_mode: "IDENTIFIED",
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
        <Field name="title" label={t("Surveys.name")} maxLength={1000} required />
        <SettingsFields value={settings} onChange={setSettings} />
      </Form>
    </Dialog>
  );
}
