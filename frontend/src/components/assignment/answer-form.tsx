"use client";

import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { ApiError, apiFetch } from "@/lib/api";
import type { AnswerProblem, MyAssignmentDetail } from "@/lib/assignment";
import { formatDateTime, timeValue } from "@/lib/format";
import { languageFor, type Answers } from "@/lib/survey";
import { useLeaveWarning } from "@/lib/use-leave-warning";
import { ErrorMessage, useAction } from "../form";
import { LanguageChoice, SurveyForm } from "../survey/survey-form";
import { Message } from "@/components/message";

const AUTOSAVE_MS = 1500;
const LONGEST_TIMER_MS = 2 ** 31 - 1;

/** Whether the time is up. The seconds come from the server: a computer's clock may be wrong. */
function usePhase(secondsLeft: number | null, grace: number) {
  const phaseAt = (left: number) => (left > 0 ? "open" : left > -grace ? "grace" : "over");
  const [phase, setPhase] = useState(secondsLeft === null ? "open" : phaseAt(secondsLeft));
  useEffect(() => {
    if (secondsLeft === null) return;
    const timers = (
      [
        ["grace", 0],
        ["over", grace],
      ] as const
    ).flatMap(([next, after]) => {
      const wait = (secondsLeft + after) * 1000;
      return wait > 0 && wait < LONGEST_TIMER_MS ? [setTimeout(() => setPhase(next), wait)] : [];
    });
    return () => timers.forEach(clearTimeout);
  }, [secondsLeft, grace]);
  return phase;
}

type Props = { assignment: MyAssignmentDetail; onSubmitted: () => void };

/** The answers of somebody who has signed in. */
export function AnswerForm({ assignment, onSubmitted }: Props) {
  const { id, attempts_used, anonymity_mode } = assignment;
  const attempt = attempts_used + 1;
  const t = useTranslations("My");
  const isTest = assignment.assessment_type === "TEST";
  const anonymous = anonymity_mode === "ANONYMOUS";
  const saveDraft = useCallback(
    (answers: Answers) =>
      apiFetch<void>(`/assignments/${id}/draft`, { method: "PUT", body: { attempt, answers } }),
    [id, attempt],
  );
  return (
    <AnswerSheet
      sheet={assignment}
      note={t(isTest ? "testNote" : anonymous ? "anonymous" : "identified")}
      isTest={isTest}
      saveDraft={anonymous ? undefined : saveDraft}
      send={(answers) =>
        apiFetch(`/assignments/${id}/submit`, { method: "POST", body: { attempt, answers } })
      }
      onSubmitted={onSubmitted}
    />
  );
}

export type Sheet = Pick<
  MyAssignmentDetail,
  "content" | "due_at" | "seconds_left" | "grace_seconds"
> & { draft?: Answers };

type SheetProps = {
  sheet: Sheet;
  /** Who will see the answers. */
  note: string;
  isTest?: boolean;
  send: (answers: Answers) => Promise<void>;
  /** Without it nothing is saved before the answers are sent. */
  saveDraft?: (answers: Answers) => Promise<void>;
  onSubmitted: () => void;
  /** What else has to be filled in, above the questions. */
  children?: ReactNode;
};

/** The questions with a button to send the answers. */
export function AnswerSheet(props: SheetProps) {
  const { sheet, note, isTest, send, saveDraft, onSubmitted, children } = props;
  const { content, due_at } = sheet;
  const phase = usePhase(sheet.seconds_left, sheet.grace_seconds);
  const t = useTranslations("My");
  const locale = useLocale();
  const [language, setLanguage] = useState(languageFor(content, locale));
  const [answers, setAnswers] = useState<Answers>(sheet.draft ?? {});
  const [saved, setSaved] = useState(answers);
  const [draftError, setDraftError] = useState<unknown>(null);
  const [problems, setProblems] = useState<AnswerProblem[]>([]);
  const { busy, error, run } = useAction();
  const form = useRef<HTMLFormElement>(null);
  const lastMoment =
    due_at && timeValue(new Date(Date.parse(due_at) + sheet.grace_seconds * 1000).toISOString());
  const dirty = answers !== saved;

  useLeaveWarning(dirty);

  useEffect(() => {
    if (!saveDraft || !dirty || busy) return;
    let active = true;
    const timer = setTimeout(() => {
      saveDraft(answers).then(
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
  }, [saveDraft, dirty, busy, answers]);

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
        await send(answers);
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
      <p className="note">
        {note}
        {due_at && ` ${t("until", { date: formatDateTime(due_at) })}`}
      </p>
      {children}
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
      {phase !== "open" && (
        <div className="time-up">
          <Message tone={phase === "grace" ? "warn" : "bad"}>
            {phase === "grace"
              ? t("timeUp", { time: lastMoment ?? "" })
              : t(isTest ? "testEnded" : "ended")}
          </Message>
        </div>
      )}
      <div className="actions">
        <button type="submit" disabled={busy}>
          {t("submit")}
        </button>
        {saveDraft && !draftError && (dirty || Object.keys(saved).length > 0) && (
          <span role="status">{dirty ? t("saving") : t("saved")}</span>
        )}
      </div>
    </form>
  );
}
