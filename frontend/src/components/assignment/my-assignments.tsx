"use client";

import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import { stateOf, type MyAssignment } from "@/lib/assignment";
import { formatDateTime } from "@/lib/format";
import { anyText } from "@/lib/survey";
import { useApi } from "@/lib/use-api";
import { LoadState } from "../load-state";
import { Pill } from "../pill";

export function MyAssignments() {
  const t = useTranslations();
  const locale = useLocale();
  const { data, error, reload } = useApi<MyAssignment[]>("/assignments");
  return (
    <section>
      <h2>{t("My.title")}</h2>
      {!data && <LoadState error={error} reload={reload} />}
      {data?.length === 0 && (
        <p role="status" className="empty">
          {t("My.empty")}
        </p>
      )}
      {!!data?.length && (
        <ul className="cards">
          {data.map((item) => (
            <li key={item.id}>
              <Link href={`/assignments/${item.id}`}>
                <strong>{anyText(item.title, locale)}</strong>
              </Link>
              <Pill state={stateOf(item)}>{t(`My.${stateOf(item)}`)}</Pill>
              {[
                item.assessment_type === "TEST" && t("AssessmentType.TEST"),
                item.can_answer &&
                  item.due_at &&
                  t("My.due", { date: formatDateTime(item.due_at) }),
                item.anonymity_mode === "ANONYMOUS" && t("Anonymity.ANONYMOUS"),
              ]
                .filter(Boolean)
                .join(" · ")}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
