"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Field } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { AudienceFilter } from "@/components/results/audience-filter";
import { Link } from "@/i18n/navigation";
import { endOfDay, formatDateTime, startOfDay } from "@/lib/format";
import { percent, query, type ResultsSummary } from "@/lib/results";
import { anyText } from "@/lib/survey";
import { useApi } from "@/lib/use-api";

export default function ResultsPage() {
  const t = useTranslations();
  const [filter, setFilter] = useState("");
  return (
    <>
      <h1>{t("Results.title")}</h1>
      <AudienceFilter
        onChange={({ school_id = "", role = "", from = "", to = "" }) =>
          setFilter(
            query({ school_id, role, opened_from: startOfDay(from), opened_to: endOfDay(to) }),
          )
        }
      >
        <Field name="from" type="date" label={t("Results.from")} />
        <Field name="to" type="date" label={t("Results.to")} />
      </AudienceFilter>
      <List filter={filter} />
    </>
  );
}

function List({ filter }: { filter: string }) {
  const t = useTranslations();
  const locale = useLocale();
  const { data, error, reload } = useApi<ResultsSummary[]>(`/admin/results${filter}`);
  if (!data) return <LoadState error={error} reload={reload} />;
  if (data.length === 0) return <p role="status">{t("Results.empty")}</p>;
  return (
    <table>
      <thead>
        <tr>
          <th scope="col">{t("Results.survey")}</th>
          <th scope="col">{t("Results.opened")}</th>
          <th scope="col">{t("Results.submitted")}</th>
          <th scope="col">{t("Results.started")}</th>
          <th scope="col">{t("Results.overdue")}</th>
          <th scope="col">{t("Users.status")}</th>
        </tr>
      </thead>
      <tbody>
        {data.map((item) => (
          <tr key={item.id}>
            <td>
              <Link href={`/admin/results/${item.id}`}>{anyText(item.title, locale)}</Link>
              <br />
              {t(`Anonymity.${item.anonymity_mode}`)}
            </td>
            <td>{formatDateTime(item.opens_at)}</td>
            <td>
              {t("Assign.doneOf", { submitted: item.submitted, recipients: item.recipients })} (
              {percent(item.submitted, item.recipients)}%)
            </td>
            <td>{item.started}</td>
            <td>{item.overdue}</td>
            <td>{t(`AssignmentStatus.${item.status}`)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
