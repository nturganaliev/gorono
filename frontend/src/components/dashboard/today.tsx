"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState, type ReactNode } from "react";
import { ErrorMessage, useAction } from "@/components/form";
import { Icon, type IconName } from "@/components/icon";
import { LoadState } from "@/components/load-state";
import { PlaceSelect, usePlaces } from "@/components/place-select";
import { toast } from "@/components/toasts";
import { Link } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import type { Attention, Today as Data } from "@/lib/dashboards";
import { formatDate } from "@/lib/format";
import { percent, query } from "@/lib/results";
import { schoolName } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { PaceChart } from "./pace-chart";
import { SurveySelect } from "./survey-select";

/** What is going on and what to do first. */
export function Today() {
  const t = useTranslations();
  const places = usePlaces();
  const [filter, setFilter] = useState({ assignment_id: "", place_id: "" });
  const found = useApi<Data>(`/admin/today${query(filter)}`);
  const data = found.latest;
  if (!data || found.error) return <LoadState error={found.error} reload={found.reload} />;
  const { survey, recipients, submitted } = data;
  return (
    <>
      <div className="board-head">
        <div>
          <h2>{t("Nav.today")}</h2>
          <p>{t("Today.text")}</p>
        </div>
        <form className="board-filter" role="search" onSubmit={(event) => event.preventDefault()}>
          {survey && (
            <SurveySelect
              surveys={data.surveys}
              value={survey.id}
              onChange={(assignment_id) => setFilter({ ...filter, assignment_id })}
            />
          )}
          <PlaceSelect
            places={places}
            value={filter.place_id}
            onChange={(place_id) => setFilter({ ...filter, place_id })}
            filter
          />
        </form>
      </div>
      <dl className="totals stats">
        <Stat
          tone="blue"
          icon="answered"
          label={t("Today.answered")}
          value={recipients ? `${percent(submitted, recipients)}%` : "—"}
        >
          {survey ? t("Areas.of", { part: submitted, total: recipients }) : t("Today.noSurvey")}
        </Stat>
        <Stat
          tone="green"
          icon="results"
          label={t("Today.today")}
          value={data.today === null ? "—" : `+${data.today}`}
        >
          {data.today !== null
            ? t("Today.yesterday", { count: data.yesterday ?? 0 })
            : survey && t("Today.noTime")}
        </Stat>
        <Stat
          tone="violet"
          icon="waiting"
          label={t("Today.left")}
          value={data.days_left === null ? "—" : t("Today.days", { count: data.days_left })}
        >
          {survey?.due_at
            ? t("Today.dueDate", { date: formatDate(survey.due_at) })
            : survey && t("Overview.noDue")}
        </Stat>
        <Stat tone="orange" icon="users" label={t("Today.waiting")} value={data.waiting}>
          {data.waiting_days !== null && t("Today.oldest", { count: data.waiting_days })}
        </Stat>
      </dl>
      <div className="board" data-wide="first">
        <section className="card">
          <div className="card-head">
            <div>
              <h3>{t("Today.chart")}</h3>
              <p>{t(caption(data), { share: percent(data.forecast ?? 0, recipients) })}</p>
            </div>
          </div>
          {data.days.length > 0 && recipients > 0 && <PaceChart data={data} />}
        </section>
        <section className="card">
          <div className="card-head">
            <div>
              <h3>{t("Today.attention")}</h3>
              <p>{t(data.attention.length ? "Today.attentionText" : "Today.allGood")}</p>
            </div>
          </div>
          <ul className="concerns">
            {data.attention.map((item) => (
              <Concern key={item.kind} item={item} data={data} placeId={filter.place_id} />
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}

/** One sentence that answers the question of the chart. */
function caption(data: Data) {
  if (!data.survey) return "Today.noSurvey";
  if (!data.recipients) return "Today.nobodyHere";
  if (data.submitted === data.recipients) return "Today.everyoneAnswered";
  if (!data.days.length) return "Today.anonymous";
  if (data.forecast !== null) return "Today.willAnswer";
  return data.survey.due_at ? "Today.lastDay" : "Today.noDeadline";
}

const LINKS = {
  NO_DIRECTOR: "/admin/users",
  WAITING: "/admin/users?status=PENDING_APPROVAL",
  NOT_ENTERED: "/admin/users?status=INVITED",
} as const;

function Concern({ item, data, placeId }: { item: Attention; data: Data; placeId: string }) {
  const t = useTranslations("Today");
  const locale = useLocale();
  const { busy, error, run } = useAction();
  const { kind, count, schools } = item;
  return (
    <li data-urgent={item.urgent}>
      <Icon name="problem" />
      <div>
        <strong>{t(`${kind}.title`, { count })}</strong>
        <small>{t(`${kind}.text`, { days: data.days_running })}</small>
        {schools.length > 0 && (
          <details>
            <summary>{t("showSchools")}</summary>
            {schools.map((school) => schoolName(school, locale)).join(", ")}
          </details>
        )}
        <ErrorMessage error={error} />
      </div>
      {kind === "SILENT_SCHOOLS" ? (
        <button
          type="button"
          className="link"
          disabled={busy}
          onClick={() =>
            run(async () => {
              const path = `/admin/assignments/${data.survey!.id}/remind`;
              const only = query({ silent_schools: "true", place_id: placeId });
              const { reminded } = await apiFetch<{ reminded: number }>(`${path}${only}`, {
                method: "POST",
              });
              toast("reminded", { count: reminded });
            })
          }
        >
          {t(`${kind}.action`)}
        </button>
      ) : (
        <Link href={LINKS[kind]}>{t(`${kind}.action`)}</Link>
      )}
    </li>
  );
}

type StatProps = {
  tone: string;
  icon: IconName;
  label: string;
  value: string | number;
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
