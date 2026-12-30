"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import type messages from "../../../messages/ru.json";
import { apiFetch, download } from "@/lib/api";
import { categoryName, pointsLine } from "@/lib/categories";
import { usePaged } from "@/lib/paging";
import {
  anyText,
  type ImportedRow,
  type Problem,
  type QuestionCheck,
  type QuestionsImported,
  type Survey,
} from "@/lib/survey";
import { Dialog } from "../dialog";
import { ErrorMessage, Field, useAction } from "../form";
import { Message } from "../message";
import { Pager } from "../pager";

type FileProblem = keyof typeof messages.QuestionImport.problem;

type Props = { survey: Survey; onDone: (done: QuestionsImported) => void; onClose: () => void };

/** Questions from an Excel file: checked and shown first, added only when confirmed. */
export function ImportDialog({ survey, onDone, onClose }: Props) {
  const t = useTranslations();
  const locale = useLocale();
  const { busy, error, run } = useAction();
  const [found, setFound] = useState<{ file: File; check: QuestionCheck } | null>(null);
  const isTest = survey.assessment_type === "TEST";
  const { category } = survey;
  // Without a category: the worst answer first, up to as many as there are.
  const scores = isTest ? [] : (category?.template.points ?? [0, 1, 2, 3]);
  const [points, setPoints] = useState(!isTest);
  const path = `/admin/surveys/${survey.id}/questions`;

  const rows = found?.check.rows ?? [];
  const count = (state: ImportedRow["state"]) => rows.filter((row) => row.state === state).length;
  const invalid = count("INVALID");
  const duplicates = count("DUPLICATE");
  const ready = rows.length - invalid - duplicates;

  // Whatever needs attention comes first.
  const order = ["INVALID", "SIMILAR", "DUPLICATE", "NEW"];
  const paged = usePaged(rows.toSorted((a, b) => order.indexOf(a.state) - order.indexOf(b.state)));

  const check = (file: File | undefined, withPoints = points) =>
    run(async () => {
      setFound(null);
      if (!file) return;
      const answer = await apiFetch<QuestionCheck>(`${path}/check?with_points=${withPoints}`, {
        method: "POST",
        body: file,
        slow: true,
      });
      setFound({ file, check: answer });
    });

  const add = ({ file, check: { digest, revision } }: NonNullable<typeof found>) =>
    run(async () => {
      const query = new URLSearchParams({ digest, revision: String(revision) });
      query.set("with_points", String(points));
      onDone(
        await apiFetch<QuestionsImported>(`${path}/import?${query}`, {
          method: "POST",
          body: file,
          slow: true,
        }),
      );
    });

  return (
    <Dialog title={t("QuestionImport.title")} onClose={onClose}>
      <div className="wide">
        <ol>
          <li>
            <p>
              {t(isTest ? "QuestionImport.testTemplate" : "QuestionImport.template")}{" "}
              {category && (
                <strong>
                  {t("QuestionImport.category", { name: categoryName(category, locale) })}
                </strong>
              )}
            </p>
            <button
              type="button"
              className="secondary"
              disabled={busy}
              onClick={() =>
                run(() =>
                  download(`${path}/template?locale=${locale}`, t("QuestionImport.templateName")),
                )
              }
            >
              {t("Import.download")}
            </button>
          </li>
          {scores.length > 0 && (
            <li>
              <label className="checkbox">
                <input
                  type="checkbox"
                  checked={points}
                  disabled={busy}
                  onChange={(event) => {
                    const wanted = event.currentTarget.checked;
                    setPoints(wanted);
                    if (found) void check(found.file, wanted); // shows the file again as chosen
                  }}
                />
                <span>
                  {t("QuestionImport.points", { points: pointsLine(scores) })}
                  <small>
                    {t(category ? "QuestionImport.pointsLater" : "QuestionImport.pointsHint")}
                  </small>
                </span>
              </label>
            </li>
          )}
          <li>
            <Field
              type="file"
              accept=".xlsx"
              label={t("QuestionImport.choose")}
              disabled={busy}
              // Choosing the same file again, once corrected, must count as a change.
              onClick={(event) => (event.currentTarget.value = "")}
              onChange={(event) => void check(event.currentTarget.files?.[0])}
            />
          </li>
        </ol>
        {busy && <p role="status">{t("App.loading")}</p>}
        <ErrorMessage error={error} />
        {found && (
          <>
            <p>{t("QuestionImport.total", { count: rows.length })}</p>
            {invalid > 0 ? (
              <Message tone="bad">{t("QuestionImport.invalid", { count: invalid })}</Message>
            ) : (
              <Message tone={ready ? "ok" : "warn"}>
                {t("QuestionImport.ready", { count: ready })}
              </Message>
            )}
            {duplicates > 0 && (
              <Message tone="warn">{t("QuestionImport.duplicates", { count: duplicates })}</Message>
            )}
            {invalid === 0 && ready > 0 && (
              <p>
                <button type="button" disabled={busy} onClick={() => void add(found)}>
                  {t("QuestionImport.add", { count: ready })}
                </button>
              </p>
            )}
            <table>
              <thead>
                <tr>
                  <th scope="col">{t("Import.row")}</th>
                  <th scope="col">{t("QuestionImport.question")}</th>
                  <th scope="col">{t("Users.status")}</th>
                </tr>
              </thead>
              <tbody>
                {paged.rows.map((row) => (
                  <tr key={row.number}>
                    <td data-label={t("Import.row")}>{row.number}</td>
                    <td>
                      <strong>{anyText(row.text, locale) || "—"}</strong>
                      <div className="muted">
                        {[
                          row.section && (anyText(row.section, locale) || "—"),
                          (isTest || category?.template.types) && t(`QuestionType.${row.type}`),
                          !row.required && t("QuestionImport.optional"),
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </div>
                      <ol className="letters">
                        {row.options.map((option, index) => (
                          <li key={index}>
                            {anyText(option, locale)}
                            {row.correct.includes(index) && (
                              <strong className="right"> ✓ {t("QuestionImport.correct")}</strong>
                            )}
                            {row.points[index] !== undefined && (
                              <span className="muted">
                                {" "}
                                · {t("Results.points", { count: row.points[index] })}
                              </span>
                            )}
                          </li>
                        ))}
                      </ol>
                    </td>
                    <td>
                      {row.problems.length === 0
                        ? t(`QuestionImport.state.${row.state as "NEW"}`)
                        : row.problems.map((problem) => (
                            <div key={problem} className="error">
                              {/* Some problems only a file can have, and not a question in the editor. */}
                              {t.has(`QuestionImport.problem.${problem as FileProblem}`)
                                ? t(`QuestionImport.problem.${problem as FileProblem}`)
                                : t(`Problems.${problem as Problem["code"]}`)}
                            </div>
                          ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <Pager {...paged.pager} />
          </>
        )}
        <div className="actions">
          <button type="button" className="secondary" disabled={busy} onClick={onClose}>
            {t("Common.cancel")}
          </button>
        </div>
      </div>
    </Dialog>
  );
}
