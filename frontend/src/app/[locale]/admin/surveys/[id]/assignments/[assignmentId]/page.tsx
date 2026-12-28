"use client";

import { useLocale, useTranslations } from "next-intl";
import { useParams } from "next/navigation";
import { useState } from "react";
import { LoadState } from "@/components/load-state";
import { Pager } from "@/components/pager";
import { PeopleTable } from "@/components/progress/people-table";
import { RemindButton } from "@/components/progress/remind-button";
import { Link } from "@/i18n/navigation";
import { usePaged } from "@/lib/paging";
import { counts, type AssignmentPeople, type SchoolProgress } from "@/lib/progress";
import { schoolName } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function AssignmentProgressPage() {
  const t = useTranslations();
  const locale = useLocale();
  const { id, assignmentId } = useParams<{ id: string; assignmentId: string }>();
  const path = `/admin/assignments/${assignmentId}`;
  const schools = useApi<SchoolProgress[]>(`${path}/schools`);
  const paged = usePaged(schools.data ?? []);
  const [chosen, setChosen] = useState<SchoolProgress | null>(null);
  const name = ({ school }: SchoolProgress) =>
    school ? schoolName(school, locale) : t("School.noSchool");

  return (
    <>
      <p>
        <Link href={`/admin/surveys/${id}/assignments`}>{t("School.backToAssignments")}</Link>
      </p>
      <h1>{t("School.who")}</h1>
      {!schools.data ? (
        <LoadState error={schools.error} reload={schools.reload} />
      ) : (
        <>
          {schools.data.some((row) => row.submitted < row.recipients) && (
            <RemindButton path={path} />
          )}
          <h2>{t("School.bySchool")}</h2>
          <table>
            <thead>
              <tr>
                <th scope="col">{t("Fields.school")}</th>
                <th scope="col">{t("School.done")}</th>
              </tr>
            </thead>
            <tbody>
              {paged.rows.map((row) => (
                <tr key={row.school?.id ?? ""}>
                  <td>
                    <button
                      type="button"
                      className="secondary small"
                      aria-pressed={row === chosen}
                      onClick={() => setChosen(row)}
                    >
                      {name(row)}
                    </button>
                  </td>
                  <td data-label={t("School.done")}>{t("Assign.doneOf", counts(row))}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pager {...paged.pager} />
          {chosen && (
            <section className="status">
              <h2>{name(chosen)}</h2>
              <People
                path={`${path}/people${chosen.school ? `?school_id=${chosen.school.id}` : ""}`}
              />
            </section>
          )}
        </>
      )}
    </>
  );
}

function People({ path }: { path: string }) {
  const { data, error, reload } = useApi<AssignmentPeople>(path);
  if (!data) return <LoadState error={error} reload={reload} />;
  return <PeopleTable people={data.people} />;
}
