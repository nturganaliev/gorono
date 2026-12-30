"use client";

import { useLocale, useTranslations } from "next-intl";
import { LoadState } from "@/components/load-state";
import { Pager } from "@/components/pager";
import { Pill } from "@/components/pill";
import { Shares } from "@/components/progress/shares";
import { Link } from "@/i18n/navigation";
import { formatDateTime } from "@/lib/format";
import { usePaged } from "@/lib/paging";
import { counts, type AssignmentProgress, type StaffMember } from "@/lib/progress";
import { anyText } from "@/lib/survey";
import { fullName } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function SchoolPage() {
  const t = useTranslations();
  return (
    <>
      <h1>{t("School.title")}</h1>
      <h2>{t("School.surveys")}</h2>
      <Surveys />
      <section className="status">
        <h2>{t("School.staff")}</h2>
        <Staff />
      </section>
    </>
  );
}

function Surveys() {
  const t = useTranslations();
  const locale = useLocale();
  const { data, error, reload } = useApi<AssignmentProgress[]>("/school/assignments");
  if (!data) return <LoadState error={error} reload={reload} />;
  if (data.length === 0)
    return (
      <p role="status" className="empty">
        {t("School.noSurveys")}
      </p>
    );
  return (
    <Shares
      rows={data.map((item) => ({
        ...counts(item),
        id: item.id,
        label: <Link href={`/school/assignments/${item.id}`}>{anyText(item.title, locale)}</Link>,
        note: (
          <>
            <Pill state={item.status}>{t(`AssignmentStatus.${item.status}`)}</Pill>{" "}
            {item.due_at && t("My.due", { date: formatDateTime(item.due_at) })}
          </>
        ),
      }))}
    />
  );
}

function Staff() {
  const t = useTranslations();
  const { data, error, reload } = useApi<StaffMember[]>("/school/staff");
  const paged = usePaged(data ?? []);
  if (!data) return <LoadState error={error} reload={reload} />;
  if (data.length === 0)
    return (
      <p role="status" className="empty">
        {t("School.noStaff")}
      </p>
    );
  return (
    <>
      <table>
        <thead>
          <tr>
            <th scope="col">{t("Users.name")}</th>
            <th scope="col">{t("Fields.role")}</th>
            <th scope="col">{t("School.doneSurveys")}</th>
          </tr>
        </thead>
        <tbody>
          {paged.rows.map((person) => (
            <tr key={person.user_id}>
              <td>{fullName(person)}</td>
              <td>{t(`Roles.${person.role}`)}</td>
              <td data-label={t("School.doneSurveys")}>{t("Assign.doneOf", counts(person))}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <Pager {...paged.pager} />
    </>
  );
}
