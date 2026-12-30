"use client";

import { useLocale, useTranslations } from "next-intl";
import { useParams } from "next/navigation";
import { useState } from "react";
import { ErrorMessage, useAction } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { AnswersBoard } from "@/components/results/answers-board";
import { AudienceFilter } from "@/components/results/audience-filter";
import { DownloadButtons } from "@/components/results/download-buttons";
import { PeopleAnswers } from "@/components/results/people-answers";
import { ScoreText } from "@/components/results/score-text";
import { SurveyForm } from "@/components/survey/survey-form";
import { Link } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import { formatDateTime, formatNumber } from "@/lib/format";
import { query, type AnswerRow, type PersonAnswers, type Results } from "@/lib/results";
import { anyText, languageFor } from "@/lib/survey";
import { fullName } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { Message } from "@/components/message";

export default function AssignmentResultsPage() {
  const t = useTranslations();
  const locale = useLocale();
  const { id } = useParams<{ id: string }>();
  const path = `/admin/results/${id}`;
  const [filter, setFilter] = useState<Record<string, string>>({});
  const [person, setPerson] = useState<(PersonAnswers & { row: AnswerRow }) | null>(null);
  const [compareWith, setCompareWith] = useState("");
  const found = useApi<Results>(`${path}${query({ ...filter, compare_with: compareWith })}`);
  const { error, reload } = found;
  // The old numbers stay in sight until the new ones arrive.
  const data = error ? undefined : found.latest;
  // Only people who see individual answers can filter, so the filter must outlive a reload.
  const [canFilter, setCanFilter] = useState(false);
  if (data?.detailed && data.channel === "ACCOUNTS" && !canFilter) setCanFilter(true);
  const { busy, error: openError, run } = useAction();

  if (person) {
    return (
      <>
        <button type="button" className="secondary" onClick={() => setPerson(null)}>
          {t("Results.close")}
        </button>
        <p className="note">
          {fullName(person.row)} · {formatDateTime(person.row.submitted_at)}
          {person.score && (
            <>
              {" · "}
              <ScoreText score={person.score} />
            </>
          )}
          {person.content.shuffle_options && (
            <>
              <br />
              {t("Results.asSeen")}
            </>
          )}
        </p>
        <SurveyForm
          content={person.content}
          language={languageFor(person.content, locale)}
          answers={person.answers}
          correct={person.correct}
        />
      </>
    );
  }

  return (
    <>
      <p>
        <Link href="/admin/results">{t("Results.back")}</Link>
      </p>
      {data && <Heading results={data} />}
      {canFilter && (
        <AudienceFilter
          onChange={({ place_id = "", school_id = "", role = "" }) => {
            setFilter({ place_id, school_id, role });
            setCompareWith("");
          }}
        />
      )}
      {!data ? (
        <LoadState error={error} reload={reload} />
      ) : (
        <>
          <dl className="totals">
            {(data.channel === "PUBLIC"
              ? (["submitted"] as const)
              : (["recipients", "started", "submitted", "overdue"] as const)
            ).map((key) => (
              <div key={key}>
                <dt>{t(`Results.${key === "recipients" ? "received" : key}`)}</dt>
                <dd>{data[key]}</dd>
              </div>
            ))}
            {data.average && (
              <div className="average">
                <dt>{t("Results.average")}</dt>
                <dd>
                  {formatNumber(data.average.percent)}%
                  <div className="detail">
                    {t(
                      data.assessment_type === "TEST"
                        ? "Results.testDetail"
                        : "Results.averageDetail",
                      {
                        points: formatNumber(data.average.points),
                        maximum: formatNumber(data.average.maximum),
                      },
                    )}
                  </div>
                </dd>
              </div>
            )}
          </dl>
          {data.hidden ? (
            <Message tone="info">
              {t(`Results.${data.hidden}`)}{" "}
              {data.hidden === "NOT_CLOSED" && (
                <Link href={`/admin/surveys/${data.survey_id}/assignments`}>
                  {t("Results.toAssignments")}
                </Link>
              )}
            </Message>
          ) : (
            <>
              <DownloadButtons results={data} filter={filter} />
              <br />
              <AnswersBoard results={data} onCompare={setCompareWith} />
            </>
          )}
          {data.detailed && (
            <section className="status">
              <h2>{t("Results.people")}</h2>
              <ErrorMessage error={openError} />
              <PeopleAnswers
                key={query(filter)}
                path={path}
                filter={filter}
                busy={busy}
                onOpen={(row) =>
                  void run(async () => {
                    const found = await apiFetch<PersonAnswers>(`${path}/answers/${row.id}`);
                    setPerson({ ...found, row });
                    window.scrollTo(0, 0);
                  })
                }
              />
            </section>
          )}
        </>
      )}
    </>
  );
}

function Heading({ results }: { results: Results }) {
  const t = useTranslations();
  const locale = useLocale();
  const access = results.detailed
    ? "detailed"
    : results.anonymity_mode === "ANONYMOUS"
      ? "anonymous"
      : "restricted";
  return (
    <>
      <h1>{anyText(results.title, locale)}</h1>
      <p className="lead">
        {[
          results.assessment_type === "TEST" && t("AssessmentType.TEST"),
          results.channel === "PUBLIC" && t("Assign.publicLink"),
          t("Surveys.version", { number: results.version_number }),
          t(`AssignmentStatus.${results.status}`),
          formatDateTime(results.opens_at),
          results.due_at && t("My.due", { date: formatDateTime(results.due_at) }),
        ]
          .filter(Boolean)
          .join(" · ")}
      </p>
      <p className="note">
        {t(`Results.${access}`)}
        {results.detailed && results.channel === "PUBLIC" && ` ${t("Results.typedNames")}`}
      </p>
    </>
  );
}
