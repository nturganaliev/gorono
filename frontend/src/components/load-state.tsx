"use client";

import { useTranslations } from "next-intl";
import { ErrorMessage } from "./form";

type Props = { error: unknown; reload: () => void };

/** What to show instead of data: still loading, or failed with a retry. */
export function LoadState({ error, reload }: Props) {
  const t = useTranslations();
  if (!error) return <p role="status">{t("App.loading")}</p>;
  return (
    <>
      <ErrorMessage error={error} />
      <button type="button" className="secondary" onClick={reload}>
        {t("Common.retry")}
      </button>
    </>
  );
}
