"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { Dialog } from "@/components/dialog";
import { Field, Form } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { Pager } from "@/components/pager";
import { Pill } from "@/components/pill";
import { apiFetch } from "@/lib/api";
import { usePaged } from "@/lib/paging";
import { schoolName, type School } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function SchoolsPage() {
  const t = useTranslations();
  const locale = useLocale();
  const schools = useApi<School[]>("/admin/schools");
  const paged = usePaged(schools.data ?? []);
  const [deleting, setDeleting] = useState<School | null>(null);
  const [editing, setEditing] = useState<School | "new" | null>(null);

  return (
    <>
      <h1>{t("Schools.title")}</h1>
      <div className="actions">
        <button type="button" onClick={() => setEditing("new")}>
          {t("Schools.add")}
        </button>
      </div>
      {!schools.data && <LoadState error={schools.error} reload={schools.reload} />}
      {schools.data?.length === 0 && <p role="status">{t("Schools.empty")}</p>}
      {!!schools.data?.length && (
        <table>
          <thead>
            <tr>
              <th scope="col">{t("Schools.code")}</th>
              <th scope="col">{t("Fields.school")}</th>
              <th scope="col">{t("Users.status")}</th>
              <th scope="col">{t("Users.actions")}</th>
            </tr>
          </thead>
          <tbody>
            {paged.rows.map((school) => (
              <tr key={school.id}>
                <td data-label={t("Schools.code")}>{school.code}</td>
                <td>
                  <strong>{schoolName(school, locale)}</strong>
                  <br />
                  {school.address}
                </td>
                <td>
                  <Pill state={school.is_active ? "ACTIVE" : ""}>
                    {school.is_active ? t("Schools.active") : t("Schools.archived")}
                  </Pill>
                </td>
                <td>
                  <div className="actions">
                    <button
                      type="button"
                      className="secondary small"
                      aria-label={`${t("Schools.edit")}: ${schoolName(school, locale)}`}
                      onClick={() => setEditing(school)}
                    >
                      {t("Schools.edit")}
                    </button>
                    {school.can_be_deleted && (
                      <button
                        type="button"
                        className="secondary small"
                        aria-label={`${t("Schools.delete")}: ${schoolName(school, locale)}`}
                        onClick={() => setDeleting(school)}
                      >
                        {t("Schools.delete")}
                      </button>
                    )}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pager {...paged.pager} />
      {deleting && (
        <ConfirmDialog
          title={t("Schools.deleteQuestion")}
          text={t("Schools.deleteText", { name: schoolName(deleting, locale) })}
          confirm={t("Schools.delete")}
          onClose={() => setDeleting(null)}
          onConfirm={async () => {
            await apiFetch(`/admin/schools/${deleting.id}`, { method: "DELETE" });
            setDeleting(null);
            schools.reload();
          }}
        />
      )}
      {editing && (
        <SchoolDialog
          school={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            schools.reload();
          }}
        />
      )}
    </>
  );
}

type Props = { school: School | null; onClose: () => void; onSaved: () => void };

function SchoolDialog({ school, onClose, onSaved }: Props) {
  const t = useTranslations();
  return (
    <Dialog title={school ? t("Schools.edit") : t("Schools.add")} onClose={onClose}>
      <Form
        submit={t("Common.save")}
        onSubmit={async ({ is_active, ...values }) => {
          await apiFetch(school ? `/admin/schools/${school.id}` : "/admin/schools", {
            method: school ? "PUT" : "POST",
            body: { ...values, is_active: !school || is_active === "on" },
          });
          onSaved();
        }}
        actions={
          <button type="button" className="secondary" onClick={onClose}>
            {t("Common.cancel")}
          </button>
        }
      >
        <Field
          name="code"
          label={t("Schools.code")}
          defaultValue={school?.code}
          maxLength={32}
          required
        />
        <Field
          name="name_ru"
          label={t("Schools.nameRu")}
          defaultValue={school?.name_ru}
          maxLength={255}
          required
        />
        <Field
          name="name_ky"
          label={t("Schools.nameKy")}
          defaultValue={school?.name_ky}
          maxLength={255}
          required
        />
        <Field
          name="address"
          label={t("Schools.address")}
          defaultValue={school?.address}
          maxLength={500}
        />
        {school && (
          <label className="checkbox">
            <input type="checkbox" name="is_active" defaultChecked={school.is_active} />
            {t("Schools.active")}
          </label>
        )}
      </Form>
    </Dialog>
  );
}
