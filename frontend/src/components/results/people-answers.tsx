"use client";

import { useLocale, useTranslations } from "next-intl";
import { formatDateTime } from "@/lib/format";
import { usePage } from "@/lib/paging";
import { query, type AnswerRow } from "@/lib/results";
import { fullName, schoolName, type Page } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { LoadState } from "../load-state";
import { Pager } from "../pager";
import { ScoreText } from "./score-text";

type Props = {
  path: string;
  filter: Record<string, string>;
  busy: boolean;
  onOpen: (row: AnswerRow) => void;
};

export function PeopleAnswers({ path, filter, busy, onOpen }: Props) {
  const t = useTranslations();
  const locale = useLocale();
  const pages = usePage();
  const {
    latest: data,
    error,
    reload,
  } = useApi<Page<AnswerRow>>(
    `${path}/answers${query({ ...filter, page: String(pages.page), limit: String(pages.size) })}`,
  );
  if (!data) return <LoadState error={error} reload={reload} />;
  if (data.items.length === 0)
    return (
      <p role="status" className="empty">
        {t("Results.noPeople")}
      </p>
    );
  const scored = data.items.some(({ score }) => score);
  return (
    <>
      <table>
        <thead>
          <tr>
            <th scope="col">{t("Users.name")}</th>
            <th scope="col">{t("Fields.role")}</th>
            <th scope="col">{t("Results.sentAt")}</th>
            {scored && <th scope="col">{t("Results.score")}</th>}
            <th scope="col">{t("Users.actions")}</th>
          </tr>
        </thead>
        <tbody>
          {data.items.map((row) => (
            <tr key={row.id}>
              <td>{fullName(row)}</td>
              <td>
                {row.role ? t(`Roles.${row.role}`) : t("Assign.publicLink")}
                {row.school && (
                  <>
                    <br />
                    {schoolName(row.school, locale)}
                  </>
                )}
              </td>
              <td>
                {formatDateTime(row.submitted_at)}
                {row.attempt_number > 1 && (
                  <>
                    <br />
                    {t("My.attempt", { number: row.attempt_number })}
                  </>
                )}
              </td>
              {scored && (
                <td data-label={t("Results.score")}>
                  <ScoreText score={row.score} />
                  {row.counted === false && (
                    <>
                      <br />
                      <small className="muted">{t("Results.counted")}</small>
                    </>
                  )}
                </td>
              )}
              <td>
                <button
                  type="button"
                  className="secondary small"
                  disabled={busy}
                  aria-label={`${t("Results.open")}: ${fullName(row)}`}
                  onClick={() => onOpen(row)}
                >
                  {t("Results.open")}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Pager {...pages} page={data.page} total={data.total} />
    </>
  );
}
