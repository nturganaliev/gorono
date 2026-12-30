"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import type { Today } from "@/lib/dashboards";
import { dateValue, formatDay } from "@/lib/format";

const HEIGHT = 260;
const EDGE = { top: 16, right: 104, bottom: 30, left: 44 };

/** Drawn in real pixels, so the letters stay readable on a phone. */
function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(640);
  useEffect(() => {
    if (!ref.current || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setWidth(Math.max(280, entry.contentRect.width));
    });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, []);
  return { ref, width };
}

/** How the answers arrive, where the present pace leads and what pace would be enough. */
export function PaceChart({ data }: { data: Today }) {
  const t = useTranslations("Today");
  const { ref, width } = useWidth();
  const [shown, setShown] = useState<number | null>(null);
  const { days, recipients, submitted, forecast } = data;
  const last = days.length - 1;
  const due = data.survey?.due_at ? dateValue(data.survey.due_at) : null;
  const span = Math.max(1, last + (due ? (data.days_left ?? 0) : 0));
  const right = due ? EDGE.right : 24;
  const x = (day: number) => EDGE.left + (day / span) * (width - EDGE.left - right);
  const y = (count: number) =>
    HEIGHT - EDGE.bottom - (count / Math.max(1, recipients)) * (HEIGHT - EDGE.top - EDGE.bottom);
  const ticks = [...new Set([0, Math.round(recipients / 2), recipients])];
  const line = days.map(({ total }, day) => `${x(day)},${y(total)}`).join(" ");
  const base = y(0);
  const nowX = x(last);
  // Two labels at one height would cover each other.
  const forecastY = forecast === null ? 0 : Math.max(y(forecast), y(recipients) + 16);
  const point = shown === null ? undefined : days[shown];
  const added = point && shown ? point.total - (days[shown - 1]?.total ?? 0) : point?.total;

  function follow(clientX: number, box: DOMRect) {
    const day = Math.round((clientX - box.left - EDGE.left) / (x(1) - x(0)) || 0);
    setShown(Math.min(last, Math.max(0, day)));
  }

  return (
    <div className="pace" ref={ref}>
      <svg
        width={width}
        height={HEIGHT}
        role="img"
        aria-label={t("chartLabel", { submitted, recipients })}
        onPointerMove={(event) =>
          follow(event.clientX, event.currentTarget.getBoundingClientRect())
        }
        onPointerLeave={() => setShown(null)}
      >
        {ticks.map((tick) => (
          <g key={tick}>
            <line className="grid" x1={EDGE.left} x2={width - right} y1={y(tick)} y2={y(tick)} />
            <text x={EDGE.left - 8} y={y(tick) + 4} textAnchor="end">
              {tick}
            </text>
          </g>
        ))}
        {due && (
          <>
            <line className="needed" x1={x(0)} y1={base} x2={x(span)} y2={y(recipients)} />
            <text x={x(span) + 8} y={y(recipients) + 4}>
              {t("everyone", { count: recipients })}
            </text>
          </>
        )}
        <polygon className="area" points={`${x(0)},${base} ${line} ${nowX},${base}`} />
        <polyline className="line" points={line} />
        {forecast !== null && (
          <>
            <line className="forecast" x1={nowX} y1={y(submitted)} x2={x(span)} y2={y(forecast)} />
            <text x={x(span) + 8} y={forecastY + 4}>
              {t("expected", { count: forecast })}
            </text>
          </>
        )}
        <circle className="now" cx={nowX} cy={y(submitted)} r={5} />
        <text x={x(0)} y={HEIGHT - 8} textAnchor={last ? "middle" : "start"}>
          {days[0] && formatDay(days[0].day)}
        </text>
        {due && (
          <text x={x(span)} y={HEIGHT - 8} textAnchor="middle">
            {t("due", { date: formatDay(due) })}
          </text>
        )}
        {nowX - x(0) > 90 && (!due || x(span) - nowX > 110) && (
          <text x={nowX} y={HEIGHT - 8} textAnchor={due ? "middle" : "end"}>
            {t("now", { date: formatDay(days[last]!.day) })}
          </text>
        )}
        {shown !== null && point && (
          <>
            <line className="cross" x1={x(shown)} x2={x(shown)} y1={EDGE.top} y2={base} />
            <circle className="now" cx={x(shown)} cy={y(point.total)} r={5} />
          </>
        )}
      </svg>
      {shown !== null && point && (
        <div className="tip" style={{ left: Math.min(Math.max(x(shown), 80), width - 80) }}>
          <strong>{formatDay(point.day)}</strong>
          {t("tip", { total: point.total, added: added ?? 0 })}
        </div>
      )}
      <p className="legend">
        <span>
          <i data-mark="got" />
          {t("got")}
        </span>
        {forecast !== null && (
          <span>
            <i data-mark="forecast" />
            {t("forecast")}
          </span>
        )}
        {due && (
          <span>
            <i data-mark="needed" />
            {t("needed")}
          </span>
        )}
      </p>
      <table className="hidden">
        <caption>{t("chart")}</caption>
        <tbody>
          {days.slice(-31).map(({ day, total }) => (
            <tr key={day}>
              <th scope="row">{formatDay(day)}</th>
              <td>{total}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
