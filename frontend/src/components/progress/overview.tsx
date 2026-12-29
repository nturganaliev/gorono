"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState, type ReactNode } from "react";
import { Hero } from "@/components/hero";
import { Icon, type IconName } from "@/components/icon";
import { LoadState } from "@/components/load-state";
import { Menu } from "@/components/menu";
import { Pager } from "@/components/pager";
import { Pill } from "@/components/pill";
import { CreateDialog } from "@/components/survey/create-dialog";
import { Link } from "@/i18n/navigation";
import { formatDate } from "@/lib/format";
import { usePaged } from "@/lib/paging";
import { counts, type CurrentSurvey, type Overview as Data } from "@/lib/progress";
import { percent } from "@/lib/results";
import { anyText } from "@/lib/survey";
import { schoolName } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { Shares } from "./shares";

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
      {data ? <Numbers data={data} /> : <LoadState error={error} reload={reload} />}
    </>
  );
}

function Numbers({ data }: { data: Data }) {
  const t = useTranslations();
  const locale = useLocale();
  const sum = (key: "recipients" | "submitted") =>
    data.surveys.reduce((total, survey) => total + survey[key], 0);
  const [done, total] = [sum("submitted"), sum("recipients")];
  return (
    <>
      <dl className="totals stats">
        <Stat
          tone="blue"
          icon="schools"
          label={t("Overview.activeSchools")}
          value={data.active_schools}
        >
          {t("Overview.staffIn", { staff: data.staff, count: data.staffed_schools })}
        </Stat>
        <Stat
          tone="green"
          icon="surveys"
          label={t("Overview.openSurveys")}
          value={data.surveys.length}
        >
          {data.planned.length > 0 && t("Overview.plannedCount", { count: data.planned.length })}
        </Stat>
        <Stat tone="violet" icon="answered" label={t("Overview.answered")} value={done}>
          {total > 0 && `${t("Overview.answeredNote", { done, total })} · ${percent(done, total)}%`}
        </Stat>
        <Stat tone="orange" icon="waiting" label={t("Overview.waiting")} value={data.waiting}>
          {data.waiting > 0 && (
            <Link href="/admin/users?status=PENDING_APPROVAL">{t("Overview.openWaiting")}</Link>
          )}
          {data.waiting > 0 && data.invited > 0 && " · "}
          {data.invited > 0 && t("Overview.invitedCount", { count: data.invited })}
        </Stat>
      </dl>
      <Surveys data={data} />
      {data.schools.length > 0 && (
        <section className="card">
          <div className="card-head">
            <Icon name="results" />
            <div>
              <h2>{t("Overview.schools")}</h2>
              <p>{t("Overview.schoolsText")}</p>
            </div>
          </div>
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

type StatProps = {
  tone: string;
  icon: IconName;
  label: string;
  value: number;
  children: ReactNode;
};

function Stat({ tone, icon, label, value, children }: StatProps) {
  return (
    <div data-tone={tone}>
      <dt>{label}</dt>
      <dd>
        <Icon name={icon} />
        {value}
      </dd>
      {children && <dd className="detail">{children}</dd>}
    </div>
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
              const main = row.id ? `${survey}/assignments/${row.id}` : `${survey}/assignments`;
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
