"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { LoadState } from "@/components/load-state";
import { Pager } from "@/components/pager";
import { Pill } from "@/components/pill";
import { CategoryDialog } from "@/components/survey/category-dialog";
import { toast } from "@/components/toasts";
import { apiFetch } from "@/lib/api";
import { categoryName, categoryText, pointsLine, type CategoryItem } from "@/lib/categories";
import { usePaged } from "@/lib/paging";
import { useApi } from "@/lib/use-api";

export default function CategoriesPage() {
  const t = useTranslations();
  const locale = useLocale();
  const categories = useApi<CategoryItem[]>("/admin/categories");
  const paged = usePaged(categories.data ?? []);
  const [editing, setEditing] = useState<CategoryItem | "new" | null>(null);
  const [deleting, setDeleting] = useState<CategoryItem | null>(null);

  /** The table in a few words, such as «4 варианта · баллы: A — 0, B — 1 · разделы». */
  const about = ({ template }: CategoryItem) =>
    [
      t(template.all_options ? "Categories.exactly" : "Categories.upTo", {
        count: template.options,
      }),
      template.points.length > 0 &&
        t("Categories.withPoints", { points: pointsLine(template.points) }),
      template.section && t("Categories.withSections"),
      template.required && t("Categories.withRequired"),
      template.types && t("Categories.withTypes"),
    ]
      .filter(Boolean)
      .join(" · ");

  return (
    <>
      <h1>{t("Categories.title")}</h1>
      <p>{t("Categories.intro")}</p>
      <div className="actions">
        <button type="button" onClick={() => setEditing("new")}>
          {t("Categories.add")}
        </button>
      </div>
      {!categories.data && <LoadState error={categories.error} reload={categories.reload} />}
      {categories.data?.length === 0 && (
        <p role="status" className="empty">
          {t("Categories.empty")}
        </p>
      )}
      {!!categories.data?.length && (
        <table>
          <thead>
            <tr>
              <th scope="col">{t("Surveys.name")}</th>
              <th scope="col">{t("Categories.table")}</th>
              <th scope="col">{t("Categories.count")}</th>
              <th scope="col">{t("Users.status")}</th>
              <th scope="col">{t("Users.actions")}</th>
            </tr>
          </thead>
          <tbody>
            {paged.rows.map((category) => {
              const name = categoryName(category, locale);
              return (
                <tr key={category.id}>
                  <td>
                    <strong>{name}</strong>
                    <br />
                    <span className="muted">{categoryText(category, locale)}</span>
                  </td>
                  <td data-label={t("Categories.table")}>{about(category)}</td>
                  <td data-label={t("Categories.count")}>{category.survey_count}</td>
                  <td>
                    <Pill state={category.is_active ? "ACTIVE" : ""}>
                      {t(category.is_active ? "Categories.on" : "Categories.off")}
                    </Pill>
                  </td>
                  <td>
                    <div className="actions">
                      <button
                        type="button"
                        className="secondary small"
                        aria-label={`${t("Schools.edit")}: ${name}`}
                        onClick={() => setEditing(category)}
                      >
                        {t("Schools.edit")}
                      </button>
                      <button
                        type="button"
                        className="secondary small"
                        aria-label={`${t("Schools.delete")}: ${name}`}
                        onClick={() => setDeleting(category)}
                      >
                        {t("Schools.delete")}
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}
      <Pager {...paged.pager} />
      {editing && (
        <CategoryDialog
          category={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            categories.reload();
          }}
        />
      )}
      {deleting && (
        <ConfirmDialog
          title={t("Categories.deleteQuestion")}
          text={t("Categories.deleteText", { name: categoryName(deleting, locale) })}
          confirm={t("Schools.delete")}
          onClose={() => setDeleting(null)}
          onConfirm={async () => {
            await apiFetch(`/admin/categories/${deleting.id}`, { method: "DELETE" });
            toast("categoryDeleted", { name: categoryName(deleting, locale) });
            setDeleting(null);
            categories.reload();
          }}
        />
      )}
    </>
  );
}
