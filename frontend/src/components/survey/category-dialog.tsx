"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { apiFetch } from "@/lib/api";
import {
  categoryName,
  LETTERS,
  NEW_TEMPLATE,
  resizePoints,
  type Category,
  type QuestionTemplate,
} from "@/lib/categories";
import { Dialog } from "../dialog";
import { Field, Form, Select } from "../form";
import { toast } from "../toasts";

type Props = { category: Category | null; onClose: () => void; onSaved: () => void };

export function CategoryDialog({ category, onClose, onSaved }: Props) {
  const t = useTranslations();
  const locale = useLocale();
  const [template, setTemplate] = useState<QuestionTemplate>(category?.template ?? NEW_TEMPLATE);
  const set = (change: Partial<QuestionTemplate>) => setTemplate({ ...template, ...change });
  const { options, points } = template;

  const tick = (name: "all_options" | "section" | "required" | "types") => (
    <label className="checkbox">
      <input
        type="checkbox"
        checked={template[name]}
        onChange={(event) => set({ [name]: event.currentTarget.checked })}
      />
      <span>
        {t(`Categories.${name}`)}
        <small>{t(`Categories.${name}_hint`)}</small>
      </span>
    </label>
  );

  return (
    <Dialog title={t(category ? "Categories.edit" : "Categories.add")} onClose={onClose}>
      <Form
        submit={t("Common.save")}
        onSubmit={async ({ is_active, ...values }) => {
          const saved = await apiFetch<Category>(
            category ? `/admin/categories/${category.id}` : "/admin/categories",
            {
              method: category ? "PUT" : "POST",
              body: { ...values, template, is_active: !category || is_active === "on" },
            },
          );
          toast("categorySaved", { name: categoryName(saved, locale) });
          onSaved();
        }}
        actions={
          <button type="button" className="secondary" onClick={onClose}>
            {t("Common.cancel")}
          </button>
        }
      >
        <Field
          name="name_ru"
          label={t("Schools.nameRu")}
          defaultValue={category?.name_ru}
          maxLength={200}
          required
        />
        <Field
          name="name_ky"
          label={t("Schools.nameKy")}
          defaultValue={category?.name_ky}
          maxLength={200}
          required
        />
        <Field
          name="description_ru"
          label={t("Categories.descriptionRu")}
          defaultValue={category?.description_ru}
          maxLength={500}
        />
        <Field
          name="description_ky"
          label={t("Categories.descriptionKy")}
          defaultValue={category?.description_ky}
          maxLength={500}
        />
        <h3>{t("Categories.table")}</h3>
        <p>
          <small className="muted">{t("Categories.tableHint")}</small>
        </p>
        <Select
          label={t("Categories.options")}
          value={options}
          onChange={(event) => {
            const count = Number(event.currentTarget.value);
            set({ options: count, points: points.length ? resizePoints(points, count) : [] });
          }}
        >
          {Array.from(LETTERS.slice(1), (_, index) => (
            <option key={index} value={index + 2}>
              {index + 2}
            </option>
          ))}
        </Select>
        {tick("all_options")}
        <label className="checkbox">
          <input
            type="checkbox"
            checked={points.length > 0}
            onChange={(event) =>
              set({ points: event.currentTarget.checked ? resizePoints([], options) : [] })
            }
          />
          <span>
            {t("Categories.points")}
            <small>{t("Categories.points_hint")}</small>
          </span>
        </label>
        {points.length > 0 && (
          <div className="point-list">
            {points.map((value, index) => (
              <Field
                key={index}
                type="number"
                label={t("Categories.pointsOf", { letter: LETTERS[index]! })}
                min={0}
                max={1000}
                step={1}
                required
                value={Number.isNaN(value) ? "" : value}
                onChange={(event) => {
                  const next = event.currentTarget.valueAsNumber; // NaN while it is empty
                  set({ points: points.map((old, place) => (place === index ? next : old)) });
                }}
              />
            ))}
          </div>
        )}
        {tick("section")}
        {tick("required")}
        {tick("types")}
        {category && (
          <label className="checkbox">
            <input type="checkbox" name="is_active" defaultChecked={category.is_active} />
            <span>
              {t("Categories.active")}
              <small>{t("Categories.active_hint")}</small>
            </span>
          </label>
        )}
      </Form>
    </Dialog>
  );
}
