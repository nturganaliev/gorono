"use client";

import { useLocale, useTranslations } from "next-intl";
import { formatNumber } from "@/lib/format";
import { percent, type QuestionResults } from "@/lib/results";
import { anyText } from "@/lib/survey";

export function QuestionResult({ question }: { question: QuestionResults }) {
  return (
    <section className="result">
      <h3>{anyText(question.text, useLocale())}</h3>
      <QuestionNumbers question={question} />
    </section>
  );
}

/** Everything about the question but its text. */
export function QuestionNumbers({ question }: { question: QuestionResults }) {
  const t = useTranslations("Results");
  const locale = useLocale();
  const { answered, options, texts, average_points, maximum_points } = question;
  return (
    <>
      <small>
        {t("answered", { count: answered })}
        {question.type === "MULTIPLE_CHOICE" && ` · ${t("multiple")}`}
        {average_points != null &&
          maximum_points != null &&
          ` · ${t("averagePoints", { points: formatNumber(average_points), maximum: maximum_points })}`}
      </small>
      {options.length > 0 && (
        // Every number is written out, so the bars only make them easier to compare.
        <table className="bars">
          <colgroup>
            <col />
            <col />
            <col />
          </colgroup>
          <thead className="hidden">
            <tr>
              <th scope="col">{t("option")}</th>
              <th scope="col" colSpan={2}>
                {t("count")}
              </th>
            </tr>
          </thead>
          <tbody>
            {options.map(({ text, count, points, correct }, index) => (
              <tr key={index}>
                <th scope="row">
                  {anyText(text, locale)}
                  {correct && <strong className="right"> ✓ {t("correctOption")}</strong>}
                  {points != null && (
                    <span className="muted"> · {t("points", { count: points })}</span>
                  )}
                </th>
                <td aria-hidden="true">
                  {count > 0 && (
                    <span className="bar" style={{ width: `${(100 * count) / answered}%` }} />
                  )}
                </td>
                <td className="value">
                  {count} · {percent(count, answered)}%
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {options.length === 0 && !texts && <p>{t("textsHidden")}</p>}
      {!!texts?.length && (
        <>
          <ul className="texts" tabIndex={0} aria-label={anyText(question.text, locale)}>
            {texts.map((text, index) => (
              <li key={index}>{text}</li>
            ))}
          </ul>
          {texts.length < answered && (
            <small>{t("shownOf", { shown: texts.length, total: answered })}</small>
          )}
        </>
      )}
    </>
  );
}
