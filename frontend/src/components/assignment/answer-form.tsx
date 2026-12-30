"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { ApiError, apiFetch } from "@/lib/api";
import type { AnswerProblem, MyAssignmentDetail } from "@/lib/assignment";
import { languageFor, type Answers } from "@/lib/survey";
import { useLeaveWarning } from "@/lib/use-leave-warning";
import { ErrorMessage, useAction } from "../form";
import { LanguageChoice, SurveyForm } from "../survey/survey-form";
import { Message } from "@/components/message";

const AUTOSAVE_MS = 1500;

type Props = { assignment: MyAssignmentDetail; onSubmitted: () => void };

export function AnswerForm({ assignment, onSubmitted }: Props) {
  const { id, content, attempts_used, anonymity_mode } = assignment;
  const t = useTranslations("My");
  const locale = useLocale();
  const [language, setLanguage] = useState(languageFor(content, locale));
  const [answers, setAnswers] = useState<Answers>(assignment.draft);
  const [saved, setSaved] = useState(answers);
  const [draftError, setDraftError] = useState<unknown>(null);
  const [problems, setProblems] = useState<AnswerProblem[]>([]);
  const { busy, error, run } = useAction();
  const form = useRef<HTMLFormElement>(null);
  const attempt = attempts_used + 1;
  const anonymous = anonymity_mode === "ANONYMOUS";
  const dirty = answers !== saved;

  useLeaveWarning(dirty);

  useEffect(() => {
    if (anonymous || !dirty || busy) return;
    let active = true;
    const timer = setTimeout(() => {
      apiFetch(`/assignments/${id}/draft`, { method: "PUT", body: { attempt, answers } }).then(
        () => {
          if (!active) return;
          setSaved(answers);
          setDraftError(null);
        },
        (caught: unknown) => active && setDraftError(caught),
      );
    }, AUTOSAVE_MS);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [anonymous, dirty, busy, id, attempt, answers]);

  useEffect(() => {
    const first = problems[0];
    if (!first) return;
    const question = form.current?.querySelector(`[data-question="${first.question_id}"]`);
    question?.scrollIntoView({ block: "center" });
    question?.querySelector<HTMLElement>("input, textarea, select")?.focus({ preventScroll: true });
  }, [problems]);

  const submit = () =>
    run(async () => {
      setProblems([]);
      try {
        await apiFetch(`/assignments/${id}/submit`, { method: "POST", body: { attempt, answers } });
      } catch (caught) {
        if (caught instanceof ApiError && caught.code === "answers_invalid") {
          setProblems(caught.details as AnswerProblem[]);
        }
        throw caught;
      }
      setSaved(answers);
      onSubmitted();
    });

  return (
    <form
      ref={form}
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      <div className="actions">
        <LanguageChoice content={content} language={language} onChange={setLanguage} />
      </div>
      <p className="note">{anonymous ? t("anonymous") : t("identified")}</p>
      <SurveyForm
        content={content}
        language={language}
        answers={answers}
        errors={Object.fromEntries(problems.map((p) => [p.question_id, t(p.code)]))}
        onChange={(question, value) => {
          setAnswers((old) => ({ ...old, [question]: value }));
          setProblems((old) =>
            old.some((p) => p.question_id === question)
              ? old.filter((p) => p.question_id !== question)
              : old,
          );
        }}
      />
      {error || draftError instanceof ApiError ? (
        <ErrorMessage error={error ?? draftError} />
      ) : (
        !!draftError && <Message tone="bad">{t("draftFailed")}</Message>
      )}
      <div className="actions">
        <button type="submit" disabled={busy}>
          {t("submit")}
        </button>
        {!anonymous && !draftError && (dirty || Object.keys(saved).length > 0) && (
          <span role="status">{dirty ? t("saving") : t("saved")}</span>
        )}
      </div>
    </form>
  );
}
