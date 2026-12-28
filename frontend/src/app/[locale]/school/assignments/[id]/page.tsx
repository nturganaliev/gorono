"use client";

import { useLocale, useTranslations } from "next-intl";
import { useParams } from "next/navigation";
import { LoadState } from "@/components/load-state";
import { PeopleTable } from "@/components/progress/people-table";
import { RemindButton } from "@/components/progress/remind-button";
import { Link } from "@/i18n/navigation";
import { formatDateTime } from "@/lib/format";
import { counts, type AssignmentPeople } from "@/lib/progress";
import { anyText } from "@/lib/survey";
import { useApi } from "@/lib/use-api";

export default function SchoolAssignmentPage() {
  const t = useTranslations();
  const locale = useLocale();
  const { id } = useParams<{ id: string }>();
  const path = `/school/assignments/${id}`;
  const { data, error, reload } = useApi<AssignmentPeople>(path);
  return (
    <>
      <p>
        <Link href="/school">{t("School.back")}</Link>
      </p>
      {!data ? (
        <LoadState error={error} reload={reload} />
      ) : (
        <>
          <h1>{anyText(data.title, locale)}</h1>
          <p className="lead">
            {[
              `${t("School.done")}: ${t("Assign.doneOf", counts(data))}`,
              t(`AssignmentStatus.${data.status}`),
              data.due_at && t("My.due", { date: formatDateTime(data.due_at) }),
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          <p className="note">
            {data.anonymity_mode === "ANONYMOUS"
              ? t("School.privacyAnonymous")
              : t("School.privacy")}
          </p>
          {data.can_remind && <RemindButton path={path} />}
          <PeopleTable people={data.people} />
        </>
      )}
    </>
  );
}
