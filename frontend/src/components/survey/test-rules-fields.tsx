"use client";

import { useTranslations } from "next-intl";
import type { TestRules } from "@/lib/survey";
import { Select } from "../form";

type Props = { value: TestRules; onChange: (value: TestRules) => void };

/** What is set for a test as a whole. */
export function TestRulesFields({ value, onChange }: Props) {
  const t = useTranslations();
  return (
    <>
      <label className="checkbox">
        <input
          type="checkbox"
          checked={value.partial_credit}
          onChange={(event) => onChange({ ...value, partial_credit: event.currentTarget.checked })}
        />
        <span>
          {t("Editor.partial")}
          <small>{t("Editor.partialHint")}</small>
        </span>
      </label>
      <Select
        label={t("Editor.review")}
        hint={t("Editor.reviewHint")}
        value={value.review}
        onChange={(event) =>
          onChange({ ...value, review: event.currentTarget.value as TestRules["review"] })
        }
      >
        {(["AFTER_END", "NEVER"] as const).map((review) => (
          <option key={review} value={review}>
            {t(`Review.${review}`)}
          </option>
        ))}
      </Select>
    </>
  );
}
