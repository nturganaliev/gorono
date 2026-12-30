import { useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { shade } from "@/lib/dashboards";
import { percent } from "@/lib/results";

type Cell = { part: number; total: number } | null;
type Props = {
  label: string;
  corner: string;
  columns: { id: string; name: string }[];
  rows: { id: string; name: ReactNode; cells: Cell[] }[];
};

/** Shares as shades of one colour. Every share is also written out. */
export function HeatTable({ label, corner, columns, rows }: Props) {
  const t = useTranslations("Areas");
  return (
    <>
      <div className="heat-frame" tabIndex={0} role="region" aria-label={label}>
        <table className="bars heat">
          <thead>
            <tr>
              <th scope="col">
                <span className="hidden">{corner}</span>
              </th>
              {columns.map(({ id, name }) => (
                <th key={id} scope="col">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ id, name, cells }) => (
              <tr key={id}>
                <th scope="row">{name}</th>
                {cells.map((cell, index) =>
                  cell?.total ? (
                    <td
                      key={index}
                      data-shade={shade(cell.part, cell.total)}
                      title={t("of", { part: cell.part, total: cell.total })}
                    >
                      {percent(cell.part, cell.total)}%
                    </td>
                  ) : (
                    <td key={index}>—</td>
                  ),
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="legend">
        {[0, 1, 2, 3, 4].map((step) => (
          <span key={step}>
            <i data-shade={step} />
            {step * 20}–{step * 20 + (step === 4 ? 20 : 19)}%
          </span>
        ))}
      </p>
    </>
  );
}
