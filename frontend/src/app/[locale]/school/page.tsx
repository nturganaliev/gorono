"use client";

import { useLocale, useTranslations } from "next-intl";
import { LoadState } from "@/components/load-state";
import { Link } from "@/i18n/navigation";
import { formatDateTime } from "@/lib/format";
import { counts, type AssignmentProgress, type StaffMember } from "@/lib/progress";
import { anyText } from "@/lib/survey";
import { fullName } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function SchoolPage() {
  const t = useTranslations();
  return (
    <>
      <h1>{t("School.title")}</h1>
      <p className="lead">{t("School.privacy")}</p>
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
  if (data.length === 0) return <p role="status">{t("School.noSurveys")}</p>;
  return (
    <table>
      <thead>
        <tr>
          <th scope="col">{t("School.survey")}</th>
          <th scope="col">{t("School.done")}</th>
          <th scope="col">{t("Users.status")}</th>
        </tr>
      </thead>
      <tbody>
        {data.map((item) => (
          <tr key={item.id}>
            <td>
              <Link href={`/school/assignments/${item.id}`}>{anyText(item.title, locale)}</Link>
            </td>
            <td>{t("Assign.doneOf", counts(item))}</td>
            <td>
              {t(`AssignmentStatus.${item.status}`)}
              {item.due_at && `, ${t("My.due", { date: formatDateTime(item.due_at) })}`}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Staff() {
  const t = useTranslations();
  const { data, error, reload } = useApi<StaffMember[]>("/school/staff");
  if (!data) return <LoadState error={error} reload={reload} />;
  if (data.length === 0) return <p role="status">{t("School.noStaff")}</p>;
  return (
    <table>
      <thead>
        <tr>
          <th scope="col">{t("Users.name")}</th>
          <th scope="col">{t("Fields.role")}</th>
          <th scope="col">{t("School.doneSurveys")}</th>
        </tr>
      </thead>
      <tbody>
        {data.map((person) => (
          <tr key={person.user_id}>
            <td>{fullName(person)}</td>
            <td>{t(`Roles.${person.role}`)}</td>
            <td>{t("Assign.doneOf", counts(person))}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
