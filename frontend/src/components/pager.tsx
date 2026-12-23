"use client";

import { useTranslations } from "next-intl";

type Props = { cursor: string | null; next: string | null; go: (cursor: string | null) => void };

export function Pager({ cursor, next, go }: Props) {
  const t = useTranslations("Common");
  if (!cursor && !next) return null;
  return (
    <div className="actions">
      {cursor && (
        <button type="button" className="secondary" onClick={() => go(null)}>
          {t("first")}
        </button>
      )}
      {next && (
        <button type="button" className="secondary" onClick={() => go(next)}>
          {t("next")}
        </button>
      )}
    </div>
  );
}
