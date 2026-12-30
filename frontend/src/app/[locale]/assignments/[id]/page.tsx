"use client";

import { useLocale, useTranslations } from "next-intl";
import { useParams } from "next/navigation";
import { useState } from "react";
import { AnswerForm } from "@/components/assignment/answer-form";
import { useSignedInUser } from "@/components/auth-provider";
import { ErrorMessage, useAction } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { ScoreText } from "@/components/results/score-text";
import { SurveyForm } from "@/components/survey/survey-form";
import { Link } from "@/i18n/navigation";
import { ApiError, apiFetch } from "@/lib/api";
import { stateOf, type MyAssignmentDetail, type SentAnswer } from "@/lib/assignment";
import { formatDateTime } from "@/lib/format";
import { anyText, languageFor } from "@/lib/survey";
import { useApi } from "@/lib/use-api";
import { Message } from "@/components/message";

export default function AssignmentPage() {
  const t = useTranslations();
  const user = useSignedInUser();
  const { id } = useParams<{ id: string }>();
  if (!user) return <p role="status">{t("App.loading")}</p>;
  return (
    <>
      <p>
        <Link href="/">{t("My.home")}</Link>
      </p>
      <MyAssignment id={id} />
    </>
  );
}

function MyAssignment({ id }: { id: string }) {
  const t = useTranslations();
  const locale = useLocale();
  const { data, error, reload } = useApi<MyAssignmentDetail>(`/assignments/${id}`);
  // The attempt the person chose to start after an earlier one.
  const [again, setAgain] = useState(0);
  const [shown, setShown] = useState<SentAnswer | null>(null);
  const { busy, error: showError, run } = useAction();
  if (error instanceof ApiError && error.code === "assignment_not_started") {
    const { opens_at } = error.details as { opens_at: string };
    return (
      <>
        <Message tone="info">{t("My.notStarted", { date: formatDateTime(opens_at) })}</Message>
        <button type="button" className="secondary" onClick={reload}>
          {t("Common.retry")}
        </button>
      </>
    );
  }
  if (!data) return <LoadState error={error} reload={reload} />;

  if (shown) {
    return (
      <>
        <button type="button" className="secondary" onClick={() => setShown(null)}>
          {t("My.backToList")}
        </button>
        {shown.score && (
          <p className="note">
            {t("My.yourScore")}: <ScoreText score={shown.score} />
          </p>
        )}
        <SurveyForm
          content={shown.content}
          language={languageFor(shown.content, locale)}
          answers={shown.answers}
          correct={shown.correct}
        />
      </>
    );
  }

  const attempt = data.attempts_used + 1;
  if (data.can_answer && (data.progress !== "SUBMITTED" || again === attempt)) {
    return (
      <AnswerForm
        key={attempt}
        assignment={data}
        onSubmitted={() => {
          reload();
          window.scrollTo(0, 0);
        }}
      />
    );
  }

  const isTest = data.assessment_type === "TEST";
  const scores = data.responses.flatMap(({ score }) => score ?? []);
  const best = scores.toSorted((a, b) => b.points - a.points)[0];

  return (
    <>
      <h1>{anyText(data.title, locale)}</h1>
      {data.attempts_used ? (
        <Message tone="ok">{t("My.thanks")}</Message>
      ) : (
        <Message tone="info">
          {data.due_at && (data.seconds_left ?? 1) <= 0
            ? t(isTest ? "My.testEndedAt" : "My.endedAt", { date: formatDateTime(data.due_at) })
            : stateOf(data) === "paused"
              ? t(isTest ? "My.testPaused" : "My.pausedText")
              : t(isTest ? "My.testEnded" : "My.ended")}
        </Message>
      )}
      {isTest && data.attempts_used > 0 && (
        <>
          {best ? (
            <dl className="totals">
              <div>
                <dt>{t(scores.length > 1 ? "My.bestScore" : "My.yourScore")}</dt>
                <dd>
                  <ScoreText score={best} />
                </dd>
              </div>
            </dl>
          ) : (
            <p>{t("My.scoreLater")}</p>
          )}
          {data.review && <p>{t(`My.review${data.review}`)}</p>}
        </>
      )}
      {!data.can_answer && Object.keys(data.draft).length > 0 && (
        <>
          <p>{t(data.status === "PAUSED" ? "My.draftWaits" : "My.draftNotSent")}</p>
          <button
            type="button"
            className="secondary"
            onClick={() =>
              setShown({ content: data.content, answers: data.draft, score: null, correct: null })
            }
          >
            {t("My.showDraft")}
          </button>
        </>
      )}
      {data.can_answer && (
        <button
          type="button"
          onClick={() => {
            setAgain(attempt);
            reload(); // the time left has changed since this page was opened
          }}
        >
          {t("My.answerAgain")}
        </button>
      )}
      {data.responses.length > 0 && (
        <section className="status">
          <h2>{t("My.sent")}</h2>
          <ul>
            {data.responses.map(({ attempt_number: number, submitted_at, score }) => (
              <li key={number}>
                <button
                  type="button"
                  className="secondary small"
                  disabled={busy}
                  onClick={() =>
                    run(async () => {
                      const path = `/assignments/${id}/responses/${number}`;
                      setShown(await apiFetch<SentAnswer>(path));
                    })
                  }
                >
                  {t("My.attempt", { number })}
                </button>{" "}
                {formatDateTime(submitted_at)}
                {score && (
                  <>
                    {" · "}
                    <ScoreText score={score} />
                  </>
                )}
              </li>
            ))}
          </ul>
          <ErrorMessage error={showError} />
        </section>
      )}
    </>
  );
}
