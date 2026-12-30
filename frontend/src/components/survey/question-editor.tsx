"use client";

import { useLocale, useTranslations } from "next-intl";
import { memo } from "react";
import {
  anyText,
  canHaveScale,
  isChoice,
  moved,
  newOption,
  pasteOptions,
  QUESTION_TYPES,
  type Language,
  type Question,
  type QuestionType,
  type Scale,
} from "@/lib/survey";
import { Select } from "../form";
import { TextFields } from "./text-fields";

export type QuestionAction = "open" | "close" | "up" | "down" | "copy" | "remove";

type Props = {
  question: Question;
  number: number;
  languages: Language[];
  open: boolean;
  invalid: boolean;
  onChange: (question: Question) => void;
  onAction: (questionId: string, action: QuestionAction) => void;
};

/** Memoised: a long survey has thousands of nodes and re-renders on every key press. */
export const QuestionEditor = memo(function QuestionEditor(props: Props) {
  const { question, number, languages, open, invalid, onChange, onAction } = props;
  const t = useTranslations();
  const locale = useLocale();
  const name = t("Editor.question", { number });

  function changeType(type: QuestionType) {
    const options = !isChoice(type)
      ? []
      : question.options.length
        ? question.options
        : [newOption(), newOption()];
    const scale = canHaveScale(type) ? question.scale : null;
    onChange({ ...question, type, options, scale });
  }

  return (
    <li id={question.id} className="question" data-invalid={invalid || undefined}>
      <div className="question-head">
        <div>
          <strong>{name}</strong> · {t(`QuestionType.${question.type}`)}
          {!open && <div>{anyText(question.text, locale) || <em>{t("Editor.emptyText")}</em>}</div>}
        </div>
        <div className="actions">
          {([open ? "close" : "open", "up", "down", "copy", "remove"] as const).map((action) => {
            const label =
              action === "open"
                ? t("Editor.edit")
                : action === "close"
                  ? t("Editor.done")
                  : t(`Editor.${action}`);
            return (
              <button
                key={action}
                type="button"
                className="secondary small"
                aria-label={`${label}: ${name}`}
                onClick={() => onAction(question.id, action)}
              >
                {label}
              </button>
            );
          })}
        </div>
      </div>
      {open && (
        <div className="question-body">
          <TextFields
            label={t("Editor.questionText")}
            value={question.text}
            languages={languages}
            onChange={(text) => onChange({ ...question, text })}
          />
          <Select
            label={t("Editor.type")}
            value={question.type}
            onChange={(event) => changeType(event.currentTarget.value as QuestionType)}
          >
            {QUESTION_TYPES.map((type) => (
              <option key={type} value={type}>
                {t(`QuestionType.${type}`)}
              </option>
            ))}
          </Select>
          {isChoice(question.type) && (
            <OptionsEditor question={question} languages={languages} onChange={onChange} />
          )}
          {canHaveScale(question.type) && (
            <Select
              label={t("Editor.scale")}
              hint={t("Editor.scaleHint")}
              value={question.scale ?? ""}
              onChange={(event) =>
                onChange({
                  ...question,
                  scale: (event.currentTarget.value || null) as Scale | null,
                })
              }
            >
              <option value="">{t("Editor.noScale")}</option>
              {(["BEST_FIRST", "BEST_LAST"] as const).map((scale) => (
                <option key={scale} value={scale}>
                  {t(`Scale.${scale}`)}
                </option>
              ))}
            </Select>
          )}
          <TextFields
            label={t("Editor.hint")}
            value={question.hint}
            languages={languages}
            onChange={(hint) => onChange({ ...question, hint })}
          />
          <label className="checkbox">
            <input
              type="checkbox"
              checked={question.required}
              onChange={(event) => onChange({ ...question, required: event.currentTarget.checked })}
            />
            {t("Editor.required")}
          </label>
        </div>
      )}
    </li>
  );
});

type OptionsProps = Pick<Props, "question" | "languages" | "onChange">;

function OptionsEditor({ question, languages, onChange }: OptionsProps) {
  const t = useTranslations("Editor");
  const { options } = question;
  const set = (next: Question["options"]) => onChange({ ...question, options: next });

  return (
    <fieldset>
      <legend>{t("options")}</legend>
      <small>{t("optionsHint")}</small>
      {options.map((option, index) => {
        const label = t("option", { number: index + 1 });
        return (
          <div key={option.id} className="option">
            <TextFields
              label={label}
              value={option.text}
              languages={languages}
              onChange={(text) => set(options.map((o) => (o === option ? { ...o, text } : o)))}
              onPasteText={(language, pasted) => {
                if (!/\n/.test(pasted.trim())) return false;
                set(pasteOptions(options, index, language, pasted));
                return true;
              }}
            />
            <div className="actions">
              <button
                type="button"
                className="secondary small"
                aria-label={`${t("up")}: ${label}`}
                disabled={index === 0}
                onClick={() => set(moved(options, index, -1))}
              >
                {t("up")}
              </button>
              <button
                type="button"
                className="secondary small"
                aria-label={`${t("remove")}: ${label}`}
                onClick={() => set(options.filter((o) => o !== option))}
              >
                {t("remove")}
              </button>
            </div>
          </div>
        );
      })}
      <button
        type="button"
        className="secondary small"
        onClick={() => set([...options, newOption()])}
      >
        {t("addOption")}
      </button>
    </fieldset>
  );
}
