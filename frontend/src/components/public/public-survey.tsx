"use client";

import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { ApiError, apiFetch } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { hasAnswered, rememberAnswered, visitOf, type PublicSurvey as Data } from "@/lib/public";
import { anyText } from "@/lib/survey";
import { useApi } from "@/lib/use-api";
import { AnswerSheet } from "../assignment/answer-form";
import { Field } from "../form";
import { LoadState } from "../load-state";
import { Message } from "../message";

/** A survey for whoever has the link. Nobody signs in here. */
export function PublicSurvey({ code }: { code: string }) {
  // Known only in the browser, not while the server prepares the page.
  const [visit, setVisit] = useState("");
  // eslint-disable-next-line react-hooks/set-state-in-effect
  useEffect(() => setVisit(visitOf(code)), [code]);
  const t = useTranslations("App");
  if (!visit) return <p role="status">{t("loading")}</p>;
  return <Visit key={visit} code={code} visit={visit} onAgain={() => setVisit(visitOf(code))} />;
}

type VisitProps = { code: string; visit: string; onAgain: () => void };

function Visit({ code, visit, onAgain }: VisitProps) {
  const t = useTranslations("Public");
  const my = useTranslations("My");
  const locale = useLocale();
  const path = `/public/surveys/${code}`;
  const { data, error, reload } = useApi<Data>(`${path}?visit=${visit}`);
  const [before] = useState(() => hasAnswered(code));
  const [sent, setSent] = useState(false);
  const [name, setName] = useState("");
  const [named, setNamed] = useState(false);

  if (sent) {
    return (
      <>
        <Message tone="ok">{my("thanks")}</Message>
        {data?.once ? (
          <p>{t("mayClose")}</p>
        ) : (
          <button type="button" onClick={onAgain}>
            {my("answerAgain")}
          </button>
        )}
      </>
    );
  }
  if (error instanceof ApiError && error.code === "assignment_not_started") {
    const { opens_at } = error.details as { opens_at: string };
    return <Message tone="info">{my("notStarted", { date: formatDateTime(opens_at) })}</Message>;
  }
  if (error instanceof ApiError && error.status < 500 && error.status !== 429) {
    const told = ["assignment_ended", "assignment_paused", "link_full"] as const;
    const reason = told.find((value) => value === error.code) ?? "link_not_found";
    return <Message tone="info">{t(reason)}</Message>;
  }
  if (!data) return <LoadState error={error} reload={reload} />;
  if (data.once && before) return <Message tone="info">{t("already")}</Message>;

  const anonymous = data.anonymity_mode === "ANONYMOUS";
  const nameField = (
    <Field
      name="full_name"
      label={t("fullName")}
      hint={t("fullNameHint")}
      value={name}
      onChange={(event) => setName(event.currentTarget.value)}
      maxLength={200}
      autoComplete="name"
      // A surname and a name; the server looks closer.
      pattern="\s*\S+\s+\S.*"
      required
    />
  );
  if (!anonymous && !named) {
    return (
      <form
        className="narrow"
        onSubmit={(event) => {
          event.preventDefault();
          setNamed(true);
          window.scrollTo(0, 0);
        }}
      >
        <h1>{anyText(data.content.title, locale)}</h1>
        <h2>{t("introduce")}</h2>
        <p>{t("identified")}</p>
        {nameField}
        <button type="submit">{t("begin")}</button>
      </form>
    );
  }
  return (
    <AnswerSheet
      sheet={data}
      note={anonymous ? t("anonymous") : t("identified")}
      send={(answers) =>
        apiFetch(`${path}/submit`, {
          method: "POST",
          body: { visit, answers, full_name: anonymous ? null : name },
        })
      }
      onSubmitted={() => {
        rememberAnswered(code);
        setSent(true);
        window.scrollTo(0, 0);
      }}
    >
      {!anonymous && nameField}
    </AnswerSheet>
  );
}
