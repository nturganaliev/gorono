"use client";

import { useLocale, useTranslations } from "next-intl";
import { categoryName, categoryText, type CategoryItem } from "@/lib/categories";
import { useApi } from "@/lib/use-api";
import { Select } from "../form";

type Props = { value: string | null; onChange: (id: string | null) => void };

export function CategorySelect({ value, onChange }: Props) {
  const t = useTranslations("Categories");
  const locale = useLocale();
  const { data = [] } = useApi<CategoryItem[]>("/admin/categories");
  const chosen = data.find(({ id }) => id === value);
  // One that is switched off is offered only to the survey that has it already.
  const offered = data.filter((category) => category.is_active || category === chosen);
  return (
    <Select
      label={t("label")}
      hint={(chosen && categoryText(chosen, locale)) || t("hint")}
      value={value ?? ""}
      onChange={(event) => onChange(event.currentTarget.value || null)}
    >
      <option value="">{t("none")}</option>
      {offered.map((category) => (
        <option key={category.id} value={category.id}>
          {categoryName(category, locale)}
        </option>
      ))}
    </Select>
  );
}
