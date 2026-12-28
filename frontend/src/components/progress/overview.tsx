"use client";

import { useLocale, useTranslations } from "next-intl";
import { LoadState } from "@/components/load-state";
import { Link } from "@/i18n/navigation";
import { formatDateTime } from "@/lib/format";
import { counts, type Overview as Data } from "@/lib/progress";
import { percent } from "@/lib/results";
import { anyText } from "@/lib/survey";
import { schoolName } from "@/lib/types";
import { useApi } from "@/lib/use-api";

/** The administrator's first page: what needs attention today. */
export function Overview() {
  const t = useTranslations();
  const locale = useLocale();
  const { data, error, reload } = useApi<Data>("/admin/overview");
  const done = (row: Data["schools"][number] | Data["surveys"][number]) =>
    `${t("Assign.doneOf", counts(row))} (${percent(row.submitted, row.recipients)}%)`;

  return (
    <>
      <h1>{t("Overview.title")}</h1>
      {!data ? (
        <LoadState error={error} reload={reload} />
      ) : (
        <>
          <p>
            {t("Overview.waiting", { count: data.waiting })}{" "}
            {data.waiting > 0 && <Link href="/admin/users">{t("Overview.openWaiting")}</Link>}
          </p>
          {data.invited > 0 && <p>{t("Overview.invited", { count: data.invited })}</p>}
          <section className="status">
            <h2>{t("Overview.surveys")}</h2>
            {data.surveys.length === 0 ? (
              <p>{t("Overview.noSurveys")}</p>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th scope="col">{t("Results.survey")}</th>
                    <th scope="col">{t("Overview.due")}</th>
                    <th scope="col">{t("School.done")}</th>
                  </tr>
                </thead>
                <tbody>
                  {data.surveys.map((survey) => (
                    <tr key={survey.id}>
                      <td>
                        <Link
                          href={`/admin/surveys/${survey.survey_id}/assignments/${survey.id}`}
                        >
                          {anyText(survey.title, locale)}
                        </Link>
                      </td>
                      <td>
                        {survey.due_at ? formatDateTime(survey.due_at) : t("Overview.noDue")}
                      </td>
                      <td>{done(survey)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </section>
          {data.surveys.length > 0 && (
            <section className="status">
              <h2>{t("Overview.schools")}</h2>
              <p>{t(data.schools.length ? "Overview.schoolsText" : "Overview.allDone")}</p>
              {data.schools.length > 0 && (
                <table>
                  <thead>
                    <tr>
                      <th scope="col">{t("Fields.school")}</th>
                      <th scope="col">{t("Overview.answers")}</th>
                      <th scope="col">{t("Overview.left")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.schools.map((row) => (
                      <tr key={row.school?.id ?? ""}>
                        <td>
                          {row.school ? schoolName(row.school, locale) : t("School.noSchool")}
                        </td>
                        <td>{done(row)}</td>
                        <td>{row.recipients - row.submitted}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </section>
          )}
        </>
      )}
    </>
  );
}
