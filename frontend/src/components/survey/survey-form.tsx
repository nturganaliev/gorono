"use client";

import { useTranslations } from "next-intl";
import { useId } from "react";
import { type Content, type Language, type Question } from "@/lib/survey";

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

/** The survey as a respondent sees it. */
export function SurveyForm({ content, language }: { content: Content; language: Language }) {
  return (
    <div lang={language} className="survey">
      <h1>{content.title[language]}</h1>
      {content.description[language] && <LinkedText text={content.description[language]} />}
      {content.sections.map((section) => (
        <section key={section.id}>
          {section.title[language] && <h2>{section.title[language]}</h2>}
          {section.description[language] && <LinkedText text={section.description[language]} />}
          {section.questions.map((question) => (
            <QuestionInput key={question.id} question={question} language={language} />
          ))}
        </section>
      ))}
    </div>
  );
}

function QuestionInput({ question, language }: { question: Question; language: Language }) {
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
  const field = {
    id,
    name: question.id,
    required,
    "aria-describedby": hint ? `${id}-hint` : undefined,
  };
  const note = hint && <small id={`${id}-hint`}>{hint}</small>;

  if (type === "SINGLE_CHOICE" || type === "MULTIPLE_CHOICE") {
    return (
      <fieldset aria-describedby={field["aria-describedby"]}>
        <legend>{title}</legend>
        {note}
        {options.map((option) => (
          <label className="checkbox" key={option.id}>
            <input
              type={type === "SINGLE_CHOICE" ? "radio" : "checkbox"}
              name={question.id}
              value={option.id}
            />
            {option.text[language]}
          </label>
        ))}
      </fieldset>
    );
  }
  return (
    <div className="field">
      <label htmlFor={id}>{title}</label>
      {note}
      {type === "SHORT_TEXT" && <input {...field} maxLength={1000} />}
      {type === "LONG_TEXT" && <textarea {...field} rows={4} maxLength={5000} />}
      {type === "DROPDOWN" && (
        <select {...field} defaultValue="">
          <option value="" disabled>
            {t("choose")}
          </option>
          {options.map((option) => (
            <option key={option.id} value={option.id}>
              {option.text[language]}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}
