"use client";

import { useLocale, useTranslations } from "next-intl";
import { memo } from "react";
import {
  anyText,
  canHaveScale,
  hasPoints,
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
import { Field, Select } from "../form";
import { TextFields } from "./text-fields";

export type QuestionAction = "open" | "close" | "up" | "down" | "copy" | "remove";

type Props = {
  question: Question;
  number: number;
  languages: Language[];
  open: boolean;
  invalid: boolean;
  isTest: boolean;
  shuffled: boolean;
  onChange: (question: Question) => void;
  onAction: (questionId: string, action: QuestionAction) => void;
};

/** Memoised: a long survey has thousands of nodes and re-renders on every key press. */
export const QuestionEditor = memo(function QuestionEditor(props: Props) {
  const { question, number, languages, open, invalid, isTest, shuffled, onChange, onAction } =
    props;
  const t = useTranslations();
  const locale = useLocale();
  const name = t("Editor.question", { number });

  function changeType(type: QuestionType) {
    let options = !isChoice(type)
      ? []
      : question.options.length
        ? question.options
        : [newOption(), newOption()];
    if (canHaveScale(type)) {
      // Only one answer can be correct now: the first one stays.
      const first = options.find(({ correct }) => correct);
      options = options.map((o) => (o.correct && o !== first ? { ...o, correct: false } : o));
    }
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
            {QUESTION_TYPES.filter((type) => !isTest || isChoice(type)).map((type) => (
              <option key={type} value={type}>
                {t(`QuestionType.${type}`)}
              </option>
            ))}
          </Select>
          {isChoice(question.type) && (
            <OptionsEditor
              question={question}
              languages={languages}
              isTest={isTest}
              onChange={onChange}
            />
          )}
          {shuffled && isChoice(question.type) && (
            <label className="checkbox">
              <input
                type="checkbox"
                checked={!!question.keep_order}
                onChange={(event) =>
                  onChange({ ...question, keep_order: event.currentTarget.checked })
                }
              />
              <span>
                {t("Editor.keepOrder")}
                <small>{t("Editor.keepOrderHint")}</small>
              </span>
            </label>
          )}
          {!isTest && canHaveScale(question.type) && (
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

type OptionsProps = Pick<Props, "question" | "languages" | "isTest" | "onChange">;

function OptionsEditor({ question, languages, isTest, onChange }: OptionsProps) {
  const t = useTranslations("Editor");
  const { options } = question;
  const canScore = !isTest && canHaveScale(question.type);
  const several = question.type === "MULTIPLE_CHOICE";
  const scored = canScore && hasPoints(question);
  const set = (next: Question["options"]) => onChange({ ...question, options: next });

  return (
    <fieldset>
      <legend>{t("options")}</legend>
      <small>
        {isTest && `${t("correctHint")} `}
        {t("optionsHint")}
      </small>
      {canScore && (
        <label className="checkbox">
          <input
            type="checkbox"
            checked={scored}
            onChange={() =>
              set(
                options.map(({ id, text }, index) =>
                  scored ? { id, text } : { id, text, points: index },
                ),
              )
            }
          />
          <span>
            {t("points")}
            <small>{t("pointsHint")}</small>
          </span>
        </label>
      )}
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
            {isTest && (
              <label className="checkbox correct">
                <input
                  type={several ? "checkbox" : "radio"}
                  name={`correct-${question.id}`}
                  aria-label={`${t("correct")}: ${label}`}
                  checked={!!option.correct}
                  onChange={(event) => {
                    const correct = event.currentTarget.checked;
                    set(
                      options.map((o) =>
                        o === option ? { ...o, correct } : several ? o : { ...o, correct: false },
                      ),
                    );
                  }}
                />
                {t("correct")}
              </label>
            )}
            {scored && (
              <div className="points">
                <Field
                  type="number"
                  min={0}
                  max={1000}
                  step={1}
                  label={t("optionPoints")}
                  aria-label={`${t("optionPoints")}: ${label}`}
                  value={option.points ?? ""}
                  onChange={(event) => {
                    const value = event.currentTarget.value;
                    const points =
                      value === "" ? null : Math.min(1000, Math.abs(Math.trunc(+value)));
                    set(options.map((o) => (o === option ? { ...o, points } : o)));
                  }}
                />
              </div>
            )}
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
        onClick={() => set([...options, scored ? { ...newOption(), points: null } : newOption()])}
      >
        {t("addOption")}
      </button>
    </fieldset>
  );
}
