"use client";

import { useLocale, useTranslations } from "next-intl";
import { Icon, type IconName } from "@/components/icon";
import { LoadState } from "@/components/load-state";
import { Link } from "@/i18n/navigation";
import { formatDateTime } from "@/lib/format";
import { counts, type Overview as Data } from "@/lib/progress";
import { percent } from "@/lib/results";
import { anyText } from "@/lib/survey";
import { schoolName } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { Shares } from "./shares";

const ICONS = {
  activeSchools: "schools",
  staff: "users",
  openSurveys: "surveys",
  answered: "answered",
  waiting: "waiting",
  invited: "invited",
} as const satisfies Record<string, IconName>;

/** The administrator's first page. */
export function Overview() {
  const t = useTranslations();
  const locale = useLocale();
  const { data, error, reload } = useApi<Data>("/admin/overview");
  if (!data) {
    return (
      <>
        <h1>{t("Overview.title")}</h1>
        <LoadState error={error} reload={reload} />
      </>
    );
  }
  const sum = (key: "recipients" | "submitted") =>
    data.surveys.reduce((total, survey) => total + survey[key], 0);
  const totals = {
    activeSchools: data.active_schools,
    staff: data.staff,
    openSurveys: data.surveys.length,
    answered: sum("recipients") ? `${percent(sum("submitted"), sum("recipients"))}%` : "—",
    waiting: data.waiting,
    invited: data.invited,
  };
  const notes: Partial<Record<keyof typeof ICONS, string>> = {
    activeSchools: t("Overview.activeSchoolsNote", { count: data.staffed_schools }),
    staff: t("Overview.staffNote"),
    answered: sum("recipients")
      ? t("Overview.answeredNote", { done: sum("submitted"), total: sum("recipients") })
      : undefined,
    invited: t("Overview.invitedNote"),
  };
  return (
    <>
      <h1>{t("Overview.title")}</h1>
      <dl className="totals">
        {(Object.keys(ICONS) as (keyof typeof ICONS)[]).map((key) => (
          <div key={key}>
            <dt>
              <Icon name={ICONS[key]} />
              {t(`Overview.${key}`)}
            </dt>
            <dd>{totals[key]}</dd>
            {notes[key] && <dd className="detail">{notes[key]}</dd>}
          </div>
        ))}
      </dl>
      {data.waiting > 0 && (
        <p>
          <Link href="/admin/users?status=PENDING_APPROVAL" className="button">
            {t("Overview.openWaiting")}
          </Link>
        </p>
      )}
      <section className="status">
        <h2>{t("Overview.surveys")}</h2>
        {data.surveys.length === 0 && <p>{t("Overview.noSurveys")}</p>}
        <Shares
          rows={data.surveys.map((survey) => ({
            ...counts(survey),
            id: survey.id,
            label: (
              <Link href={`/admin/surveys/${survey.survey_id}/assignments/${survey.id}`}>
                {anyText(survey.title, locale)}
              </Link>
            ),
            note: survey.due_at
              ? t("Overview.due", { date: formatDateTime(survey.due_at) })
              : t("Overview.noDue"),
          }))}
        />
      </section>
      {data.schools.length > 0 && (
        <section className="status">
          <h2>{t("Overview.schools")}</h2>
          <p>{t("Overview.schoolsText")}</p>
          <Shares
            rows={data.schools.map((row) => ({
              ...counts(row),
              id: row.school?.id ?? "",
              label: row.school ? schoolName(row.school, locale) : t("School.noSchool"),
            }))}
          />
        </section>
      )}
    </>
  );
}
