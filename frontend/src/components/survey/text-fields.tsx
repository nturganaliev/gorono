"use client";

import { useId, type ClipboardEvent } from "react";
import { LANGUAGE_NAMES } from "@/i18n/routing";
import type { Language, Text } from "@/lib/survey";

type Props = {
  label: string;
  value: Text;
  languages: Language[];
  onChange: (value: Text) => void;
  multiline?: boolean;
  maxLength?: number;
  onPasteText?: (language: Language, pasted: string) => boolean;
};

/** One input for each language of the survey. */
export function TextFields(props: Props) {
  const { label, value, languages, onChange, multiline, maxLength = 1000, onPasteText } = props;
  const id = useId();
  return (
    <div className="translations">
      {languages.map((language) => {
        const input = {
          id: `${id}-${language}`,
          lang: language,
          value: value[language],
          maxLength,
          onChange: (event: { currentTarget: { value: string } }) =>
            onChange({ ...value, [language]: event.currentTarget.value }),
          onPaste: (event: ClipboardEvent) => {
            if (onPasteText?.(language, event.clipboardData.getData("text"))) {
              event.preventDefault();
            }
          },
        };
        return (
          <div className="field" key={language}>
            <label htmlFor={input.id}>
              {label}
              {languages.length > 1 && <span lang={language}> · {LANGUAGE_NAMES[language]}</span>}
            </label>
            {multiline ? <textarea rows={3} {...input} /> : <input {...input} />}
          </div>
        );
      })}
    </div>
  );
}
