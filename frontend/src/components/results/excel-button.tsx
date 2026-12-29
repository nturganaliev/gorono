"use client";

import { useLocale, useTranslations } from "next-intl";
import { download } from "@/lib/api";
import { query, type ResultsSummary } from "@/lib/results";
import { ErrorMessage, useAction } from "../form";
import { Menu } from "../menu";

type Props = { results: ResultsSummary; filter: Record<string, string> };

/** The Excel report of one survey, right in the list. */
export function ExcelButton({ results, filter }: Props) {
  const t = useTranslations("Results");
  const locale = useLocale();
  const { busy, error, run } = useAction();
  const isNarrowed = Object.values(filter).some(Boolean);
  if (results.hidden) return <small>{t(`${results.hidden}_short`)}</small>;
  // The totals of one school or position are only for those who may see answers.
  if (isNarrowed && !results.detailed) return "—";

  const get = (kind: "summary" | "answers") => () =>
    run(() =>
      download(
        `/admin/results/${results.id}/export${query({ ...filter, kind, format: "xlsx", locale })}`,
        `${results.code}-${kind}.xlsx`,
      ),
    );
  const label = `${t("excel")}: ${results.code}`;
  return (
    <>
      {results.detailed ? (
        <Menu label={label} className="secondary small" button={t("excel")}>
          <button type="button" disabled={busy} onClick={get("summary")}>
            {t("summaryXlsx")}
          </button>
          <button type="button" disabled={busy} onClick={get("answers")}>
            {t("answersXlsx")}
          </button>
        </Menu>
      ) : (
        <button
          type="button"
          className="secondary small"
          aria-label={label}
          disabled={busy}
          onClick={get("summary")}
        >
          {t("excel")}
        </button>
      )}
      <ErrorMessage error={error} />
    </>
  );
}
