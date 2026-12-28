"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Dialog } from "@/components/dialog";
import { Field, Form } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { SettingsFields } from "@/components/survey/settings-fields";
import { Link, useRouter } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import {
  anyText,
  emptyText,
  newSection,
  type Survey,
  type SurveySettings,
  type SurveySummary,
} from "@/lib/survey";
import { useApi } from "@/lib/use-api";

export default function SurveysPage() {
  const t = useTranslations();
  const locale = useLocale();
  const surveys = useApi<SurveySummary[]>("/admin/surveys");
  const [creating, setCreating] = useState(false);
  const [copying, setCopying] = useState<SurveySummary | null>(null);

  return (
    <>
      <h1>{t("Surveys.title")}</h1>
      <div className="actions">
        <button type="button" onClick={() => setCreating(true)}>
          {t("Surveys.add")}
        </button>
      </div>
      {!surveys.data && <LoadState error={surveys.error} reload={surveys.reload} />}
      {surveys.data?.length === 0 && <p role="status">{t("Surveys.empty")}</p>}
      {!!surveys.data?.length && (
        <table>
          <thead>
            <tr>
              <th scope="col">{t("Surveys.name")}</th>
              <th scope="col">{t("Editor.kind")}</th>
              <th scope="col">{t("Editor.anonymity")}</th>
              <th scope="col">{t("Users.status")}</th>
              <th scope="col">{t("Users.actions")}</th>
            </tr>
          </thead>
          <tbody>
            {surveys.data.map((survey) => {
              const latest = survey.versions[0]?.version_number;
              return (
                <tr key={survey.id}>
                  <td>
                    <Link href={`/admin/surveys/${survey.id}`}>
                      {anyText(survey.title, locale) || t("Surveys.untitled")}
                    </Link>
                    <br />
                    {survey.code}
                    {latest && (
                      <>
                        {" · "}
                        <Link href={`/admin/surveys/${survey.id}/assignments`}>
                          {t("Assign.title")}
                        </Link>
                      </>
                    )}
                  </td>
                  <td>{t(`SurveyKind.${survey.kind}`)}</td>
                  <td>{t(`Anonymity.${survey.anonymity_mode}`)}</td>
                  <td>
                    {t(`SurveyStatus.${survey.status}`)}
                    {latest && `, ${t("Surveys.version", { number: latest })}`}
                    {survey.status === "PUBLISHED" && survey.has_unpublished_changes && (
                      <>
                        <br />
                        {t("Surveys.unpublished")}
                      </>
                    )}
                  </td>
                  <td>
                    <button
                      type="button"
                      className="secondary small"
                      aria-label={`${t("Surveys.copy")}: ${survey.code}`}
                      onClick={() => setCopying(survey)}
                    >
                      {t("Surveys.copy")}
                    </button>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      {creating && <CreateDialog onClose={() => setCreating(false)} />}
      {copying && <CopyDialog survey={copying} onClose={() => setCopying(null)} />}
    </>
  );
}

type CopyProps = { survey: SurveySummary; onClose: () => void };

function CopyDialog({ survey, onClose }: CopyProps) {
  const t = useTranslations();
  const locale = useLocale();
  const router = useRouter();
  return (
    <Dialog title={t("Surveys.copyTitle")} onClose={onClose}>
      <p>
        <strong>{anyText(survey.title, locale) || survey.code}</strong>
      </p>
      <p>{t("Surveys.copyText")}</p>
      <Form
        submit={t("Surveys.copy")}
        onSubmit={async (body) => {
          const path = `/admin/surveys/${survey.id}/copy`;
          const copy = await apiFetch<Survey>(path, { method: "POST", body });
          router.push(`/admin/surveys/${copy.id}`);
        }}
        actions={
          <button type="button" className="secondary" onClick={onClose}>
            {t("Common.cancel")}
          </button>
        }
      >
        <Field name="code" label={t("Surveys.newCode")} maxLength={32} required />
      </Form>
    </Dialog>
  );
}

function CreateDialog({ onClose }: { onClose: () => void }) {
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
