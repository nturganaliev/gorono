"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Today } from "@/components/dashboard/today";
import { Hero } from "@/components/hero";
import { Icon } from "@/components/icon";
import { LoadState } from "@/components/load-state";
import { Menu } from "@/components/menu";
import { Pager } from "@/components/pager";
import { Pill } from "@/components/pill";
import { CreateDialog } from "@/components/survey/create-dialog";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import { usePaged } from "@/lib/paging";
import type { CurrentSurvey, Overview as Data } from "@/lib/progress";
import { percent } from "@/lib/results";
import { anyText } from "@/lib/survey";
import { useApi } from "@/lib/use-api";

/** The administrator's first page. */
export function Overview() {
  const t = useTranslations();
  const { data, error, reload } = useApi<Data>("/admin/overview");
  return (
    <>
      <Hero>
        <h1>{t("App.short")}</h1>
        <p className="slogan">{t("App.slogan")}</p>
        <p className="lead">{t("App.purpose")}</p>
      </Hero>
      <Today />
      {data ? <Surveys data={data} /> : <LoadState error={error} reload={reload} />}
    </>
  );
}

type Row = Pick<Data["ready"][number], "survey_id" | "title"> &
  Partial<CurrentSurvey> & { state: "ACTIVE" | "ready" | "planned" };

/** What goes on now, what is ready to be sent and what will start later. */
function Surveys({ data }: { data: Data }) {
  const t = useTranslations();
  const locale = useLocale();
  const [creating, setCreating] = useState(false);
  const paged = usePaged<Row>([
    ...data.surveys.map((survey) => ({ ...survey, state: "ACTIVE" as const })),
    ...data.ready.map((survey) => ({ ...survey, state: "ready" as const })),
    ...data.planned.map((survey) => ({ ...survey, state: "planned" as const })),
  ]);
  const states = {
    ACTIVE: t("Overview.active"),
    ready: t("Overview.ready"),
    planned: t("Overview.planned"),
  };
  return (
    <section className="card">
      <div className="card-head">
        <Icon name="list" />
        <h2>{t("Surveys.title")}</h2>
        <button type="button" onClick={() => setCreating(true)}>
          <Icon name="add" />
          {t("Surveys.add")}
        </button>
      </div>
      {paged.rows.length === 0 ? (
        <p>{t("Overview.noSurveys")}</p>
      ) : (
        <table className="current">
          <thead>
            <tr>
              <th scope="col">{t("Surveys.name")}</th>
              <th scope="col">{t("Overview.activeSchools")}</th>
              <th scope="col">{t("Users.status")}</th>
              <th scope="col">{t("Overview.starts")}</th>
              <th scope="col">{t("Overview.ends")}</th>
              <th scope="col">{t("Overview.answered")}</th>
              <th scope="col">{t("Users.actions")}</th>
            </tr>
          </thead>
          <tbody>
            {paged.rows.map((row) => {
              const title = anyText(row.title, locale);
              const survey = `/admin/surveys/${row.survey_id}`;
              const isPublic = row.channel === "PUBLIC";
              const main =
                row.id && !isPublic ? `${survey}/assignments/${row.id}` : `${survey}/assignments`;
              const [icon, action] = (
                {
                  ACTIVE: ["results", "Overview.openProgress"],
                  ready: ["play", "Overview.assign"],
                  planned: ["edit", "Overview.openPlanned"],
                } as const
              )[row.state];
              const { recipients = 0, submitted = 0 } = row;
              return (
                <tr key={row.id ?? row.survey_id}>
                  <td>
                    <Link href={main}>{title}</Link>
                    {!!row.roles?.length && (
                      <small>{row.roles.map((role) => t(`Roles.${role}`)).join(", ")}</small>
                    )}
                    {isPublic && <small>{t("Assign.publicLink")}</small>}
                  </td>
                  <td data-label={t("Overview.activeSchools")}>
                    {row.schools ? (
                      <span className="pill">
                        {t("Overview.schoolCount", { count: row.schools })}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td>
                    <span className="dotted">
                      <Pill state={row.state}>{states[row.state]}</Pill>
                    </span>
                  </td>
                  <td data-label={t("Overview.starts")}>
                    {row.opens_at ? formatDate(row.opens_at) : "—"}
                  </td>
                  <td data-label={t("Overview.ends")}>
                    {row.due_at ? formatDate(row.due_at) : row.id ? t("Overview.noDue") : "—"}
                  </td>
                  <td data-label={t("Overview.answered")}>
                    {row.state === "ACTIVE" && recipients > 0 ? (
                      <>
                        <span className="nowrap">
                          {submitted} / {recipients} · {percent(submitted, recipients)}%
                        </span>
                        <span className="meter" aria-hidden="true">
                          <span
                            className="bar"
                            style={{ width: `${(100 * submitted) / recipients}%` }}
                          />
                        </span>
                      </>
                    ) : isPublic && row.state === "ACTIVE" ? (
                      submitted
                    ) : (
                      "—"
                    )}
                  </td>
                  <td>
                    <div className="row-actions">
                      <Link href={main} aria-label={`${t(action)}: ${title}`} title={t(action)}>
                        <Icon name={icon} />
                      </Link>
                      <Menu label={`${t("Overview.more")}: ${title}`} button={<Icon name="more" />}>
                        <Link href={survey}>{t("Overview.openSurvey")}</Link>
                        <Link href={`${survey}/assignments`}>{t("Assign.title")}</Link>
                        {row.state === "ACTIVE" && (
                          <Link href={`/admin/results/${row.id}`}>{t("Nav.results")}</Link>
                        )}
                      </Menu>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <Pager {...paged.pager} />
      {creating && <CreateDialog onClose={() => setCreating(false)} />}
    </section>
  );
}
