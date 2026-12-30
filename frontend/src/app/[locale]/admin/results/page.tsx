"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Field } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { AudienceFilter } from "@/components/results/audience-filter";
import { ExcelButton } from "@/components/results/excel-button";
import { Pager } from "@/components/pager";
import { Pill } from "@/components/pill";
import { Link } from "@/i18n/navigation";
import { endOfDay, formatDateTime, startOfDay } from "@/lib/format";
import { usePaged } from "@/lib/paging";
import { percent, query, type ResultsSummary } from "@/lib/results";
import { anyText } from "@/lib/survey";
import { useApi } from "@/lib/use-api";

export default function ResultsPage() {
  const t = useTranslations();
  const [filter, setFilter] = useState<Record<string, string | null>>({});
  return (
    <>
      <h1>{t("Results.title")}</h1>
      <AudienceFilter
        onChange={({ place_id = "", school_id = "", role = "", from = "", to = "" }) =>
          setFilter({
            place_id,
            school_id,
            role,
            opened_from: startOfDay(from),
            opened_to: endOfDay(to),
          })
        }
      >
        <Field name="from" type="date" label={t("Results.from")} />
        <Field name="to" type="date" label={t("Results.to")} />
      </AudienceFilter>
      <List filter={filter} />
    </>
  );
}

function List({ filter }: { filter: Record<string, string | null> }) {
  const t = useTranslations();
  const locale = useLocale();
  const { data, error, reload } = useApi<ResultsSummary[]>(`/admin/results${query(filter)}`);
  const paged = usePaged(data ?? []);
  const { place_id = "", school_id = "", role = "" } = filter;
  const audience = { place_id: place_id ?? "", school_id: school_id ?? "", role: role ?? "" };
  if (!data) return <LoadState error={error} reload={reload} />;
  if (data.length === 0)
    return (
      <p role="status" className="empty">
        {t("Results.empty")}
      </p>
    );
  return (
    <>
      <table>
        <thead>
          <tr>
            <th scope="col">{t("Results.survey")}</th>
            <th scope="col">{t("Results.opened")}</th>
            <th scope="col">{t("Results.submitted")}</th>
            <th scope="col">{t("Results.started")}</th>
            <th scope="col">{t("Results.overdue")}</th>
            <th scope="col">{t("Users.status")}</th>
            <th scope="col">{t("Results.download")}</th>
          </tr>
        </thead>
        <tbody>
          {paged.rows.map((item) => (
            <tr key={item.id}>
              <td>
                <Link href={`/admin/results/${item.id}`}>{anyText(item.title, locale)}</Link>
                <br />
                {item.assessment_type === "TEST"
                  ? t("AssessmentType.TEST")
                  : t(`Anonymity.${item.anonymity_mode}`)}
                {item.channel === "PUBLIC" && ` · ${t("Assign.publicLink")}`}
              </td>
              <td data-label={t("Results.opened")}>{formatDateTime(item.opens_at)}</td>
              <td data-label={t("Results.submitted")}>
                {item.channel === "PUBLIC"
                  ? item.submitted
                  : `${t("Assign.doneOf", { submitted: item.submitted, recipients: item.recipients })} (${percent(item.submitted, item.recipients)}%)`}
              </td>
              <td data-label={t("Results.started")}>
                {item.channel === "PUBLIC" ? "—" : item.started}
              </td>
              <td data-label={t("Results.overdue")}>
                {item.channel === "PUBLIC" ? "—" : item.overdue}
              </td>
              <td>
                <Pill state={item.status}>{t(`AssignmentStatus.${item.status}`)}</Pill>
              </td>
              <td data-label={t("Results.download")}>
                <ExcelButton results={item} filter={audience} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Pager {...paged.pager} />
    </>
  );
}
