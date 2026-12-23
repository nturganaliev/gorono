"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Dialog } from "@/components/dialog";
import { Field, Form } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { apiFetch } from "@/lib/api";
import { schoolName, type School } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function SchoolsPage() {
  const t = useTranslations();
  const locale = useLocale();
  const schools = useApi<School[]>("/admin/schools");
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
            {schools.data.map((school) => (
              <tr key={school.id}>
                <td>{school.code}</td>
                <td>
                  <strong>{schoolName(school, locale)}</strong>
                  <br />
                  {school.address}
                </td>
                <td>{school.is_active ? t("Schools.active") : t("Schools.archived")}</td>
                <td>
                  <button
                    type="button"
                    className="secondary"
                    aria-label={`${t("Schools.edit")}: ${schoolName(school, locale)}`}
                    onClick={() => setEditing(school)}
                  >
                    {t("Schools.edit")}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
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
