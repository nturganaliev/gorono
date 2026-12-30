"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";
import { LANGUAGE_NAMES } from "@/i18n/routing";
import type { Answers, Content, Language, Question } from "@/lib/survey";

/** Plain text in which web addresses become links. */
function LinkedText({ text }: { text: string }) {
  return (
    <p className="prose">
      {text.split(/(https:\/\/[^\s<>"]+)/).map((part, index) =>
        index % 2 ? (
          <a key={index} href={part} target="_blank" rel="noopener noreferrer">
            {part}
          </a>
        ) : (
          part
        ),
      )}
    </p>
  );
}

type LanguageProps = {
  content: Content;
  language: Language;
  onChange: (language: Language) => void;
};

/** Nothing when the survey has only one language. */
export function LanguageChoice({ content, language, onChange }: LanguageProps) {
  if (content.languages.length < 2) return null;
  return content.languages.map((value) => (
    <button
      key={value}
      type="button"
      className="secondary"
      lang={value}
      aria-pressed={value === language}
      onClick={() => onChange(value)}
    >
      {LANGUAGE_NAMES[value]}
    </button>
  ));
}

type Props = {
  content: Content;
  language: Language;
  answers: Answers;
  /** Without it, the answers are only shown. */
  onChange?: (questionId: string, value: string | string[]) => void;
  /** What to say next to a question. */
  errors?: Record<string, string>;
  /** The correct options of a test, shown together with what was chosen. */
  correct?: string[] | null;
};

/** The survey as a respondent sees it. */
export function SurveyForm({ content, language, answers, onChange, errors = {}, correct }: Props) {
  return (
    <div lang={language} className="survey">
      <h1>{content.title[language]}</h1>
      {content.description[language] && <LinkedText text={content.description[language]} />}
      <fieldset disabled={!onChange}>
        {content.sections.map((section) => (
          <section key={section.id}>
            {section.title[language] && <h2>{section.title[language]}</h2>}
            {section.description[language] && <LinkedText text={section.description[language]} />}
            {section.questions.map((question) => (
              <QuestionInput
                key={question.id}
                question={question}
                language={language}
                answer={answers[question.id]}
                error={errors[question.id]}
                correct={correct}
                onChange={(value) => onChange?.(question.id, value)}
              />
            ))}
          </section>
        ))}
      </fieldset>
    </div>
  );
}

type QuestionProps = {
  question: Question;
  language: Language;
  answer: string | string[] | undefined;
  error: string | undefined;
  correct: string[] | null | undefined;
  onChange: (value: string | string[]) => void;
};

function QuestionInput(props: QuestionProps) {
  const { question, language, answer = "", error, correct, onChange } = props;
  const t = useTranslations("Editor");
  const id = useId();
  const { type, required, options } = question;
  const hint = question.hint[language];
  const title = (
    <>
      {question.text[language]}
      {required && (
        <span className="error" title={t("requiredMark")}>
          {" *"}
        </span>
      )}
    </>
  );
  const described =
    [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ") || undefined;
  const notes = (
    <>
      {hint && <small id={`${id}-hint`}>{hint}</small>}
      {error && (
        <small id={`${id}-error`} className="error">
          {error}
        </small>
      )}
    </>
  );

  if (type === "SINGLE_CHOICE" || type === "MULTIPLE_CHOICE") {
    const single = type === "SINGLE_CHOICE";
    const chosen = Array.isArray(answer) ? answer : [answer];
    const toggle = (option: string) =>
      chosen.includes(option)
        ? chosen.filter((value) => value !== option)
        : [...chosen.filter(Boolean), option];
    return (
      <fieldset aria-describedby={described} data-question={question.id}>
        <legend>{title}</legend>
        {notes}
        {options.map((option) => (
          <label className="checkbox" key={option.id}>
            <input
              type={single ? "radio" : "checkbox"}
              name={question.id}
              checked={chosen.includes(option.id)}
              onChange={() => onChange(single ? option.id : toggle(option.id))}
            />
            {option.text[language]}
            {correct && (
              <Verdict correct={correct.includes(option.id)} chosen={chosen.includes(option.id)} />
            )}
          </label>
        ))}
      </fieldset>
    );
  }
  const field = {
    id,
    value: String(answer),
    "aria-required": required,
    "aria-invalid": !!error,
    "aria-describedby": described,
    onChange: (event: { currentTarget: { value: string } }) => onChange(event.currentTarget.value),
  };
  return (
    <div className="field" data-question={question.id}>
      <label htmlFor={id}>{title}</label>
      {notes}
      {type === "SHORT_TEXT" && <input {...field} maxLength={1000} />}
      {type === "LONG_TEXT" && <textarea {...field} rows={4} maxLength={5000} />}
      {type === "DROPDOWN" && (
        <select {...field}>
          <option value="">{t("choose")}</option>
          {options.map((option) => (
            <option key={option.id} value={option.id}>
              {option.text[language]}
            </option>
          ))}
        </select>
      )}
      {correct && type === "DROPDOWN" && (
        <p>
          {options
            .filter(({ id: value }) => correct.includes(value) || value === answer)
            .map(({ id: value, text }) => (
              <span key={value}>
                {text[language]}
                <Verdict correct={correct.includes(value)} chosen={value === answer} />{" "}
              </span>
            ))}
        </p>
      )}
    </div>
  );
}

/** Next to an option of a finished test. In words, not only in colour. */
function Verdict({ correct, chosen }: { correct: boolean; chosen: boolean }) {
  const t = useTranslations("My");
  if (correct) return <strong className="right"> ✓ {t("correct")}</strong>;
  return chosen ? <strong className="error"> ✗ {t("mistake")}</strong> : null;
}
