"use client";

import { useLocale, useTranslations } from "next-intl";
import { download } from "@/lib/api";
import { query, type Results } from "@/lib/results";
import { ErrorMessage, useAction } from "../form";

type Props = { results: Results; filter: Record<string, string> };

export function DownloadButtons({ results, filter }: Props) {
  const t = useTranslations("Results");
  const locale = useLocale();
  const { busy, error, run } = useAction();
  const kinds = results.detailed ? (["summary", "answers"] as const) : (["summary"] as const);
  const files = kinds.flatMap((kind) => [
    { kind, format: "xlsx", label: t(`${kind}Xlsx`) },
    { kind, format: "csv", label: t(`${kind}Csv`) },
  ]);
  return (
    <>
      <h2>{t("download")}</h2>
      <div className="actions">
        {files.map(({ kind, format, label }) => (
          <button
            key={label}
            type="button"
            className="secondary small"
            disabled={busy}
            onClick={() =>
              run(() =>
                download(
                  `/admin/results/${results.id}/export${query({ ...filter, kind, format, locale })}`,
                  `${results.code}-${kind}.${format}`,
                ),
              )
            }
          >
            {label}
          </button>
        ))}
      </div>
      <ErrorMessage error={error} />
    </>
  );
}
