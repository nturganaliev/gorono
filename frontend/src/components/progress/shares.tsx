import { useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { Pager } from "@/components/pager";
import { usePaged } from "@/lib/paging";
import { counts } from "@/lib/progress";
import { percent } from "@/lib/results";

type Share = {
  id: string;
  label: ReactNode;
  note?: ReactNode;
  recipients: number;
  submitted: number;
};

/** The numbers are written out, so the bars only make them easier to compare. */
export function Shares({ rows }: { rows: Share[] }) {
  const t = useTranslations("Assign");
  const paged = usePaged(rows);
  return (
    <>
      <ul className="shares">
        {paged.rows.map(({ id, label, note, ...row }) => (
          <li key={id}>
            <div>
              {label}
              {note && <small>{note}</small>}
            </div>
            <span className="meter" aria-hidden="true">
              {row.submitted > 0 && (
                <span
                  className="bar"
                  style={{ width: `${(100 * row.submitted) / row.recipients}%` }}
                />
              )}
            </span>
            <span className="value">
              {t("doneOf", counts(row))} · {percent(row.submitted, row.recipients)}%
            </span>
          </li>
        ))}
      </ul>
      <Pager {...paged.pager} />
    </>
  );
}
