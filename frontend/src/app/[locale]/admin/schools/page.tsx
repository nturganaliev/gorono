"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { ConfirmDialog } from "@/components/confirm-dialog";
import { Dialog } from "@/components/dialog";
import { Field, Form, Select } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { Pager } from "@/components/pager";
import { FullAddress, PlaceSelect, usePlaces } from "@/components/place-select";
import { Pill } from "@/components/pill";
import { apiFetch } from "@/lib/api";
import { usePaged } from "@/lib/paging";
import { fullAddress, isWithin, pathTo, placeLine, type Place } from "@/lib/places";
import { schoolName, type School } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function SchoolsPage() {
  const t = useTranslations();
  const locale = useLocale();
  const schools = useApi<School[]>("/admin/schools");
  const places = usePlaces();
  const [place, setPlace] = useState("");
  const [text, setText] = useState("");
  const wanted = text.trim().toLocaleLowerCase(locale);
  const found = (schools.data ?? []).filter(
    (school) =>
      isWithin(places, school, place) &&
      [school.name_ru, school.name_ky, school.code].some((value) =>
        value.toLocaleLowerCase(locale).includes(wanted),
      ),
  );
  const paged = usePaged(found);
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
        <div className="filters">
          <Field
            type="search"
            label={t("Schools.search")}
            value={text}
            onChange={(event) => {
              setText(event.currentTarget.value);
              paged.pager.go(1);
            }}
          />
          <PlaceSelect
            places={places}
            value={place}
            onChange={(value) => {
              setPlace(value);
              paged.pager.go(1);
            }}
            filter
          />
        </div>
      )}
      {!!schools.data?.length && !found.length && <p role="status">{t("Schools.notFound")}</p>}
      {found.length > 0 && (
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
                  {[placeLine(places, school, locale), school.address].filter(Boolean).join(", ")}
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
                    <button
                      type="button"
                      className="secondary small"
                      aria-label={`${t("Schools.delete")}: ${schoolName(school, locale)}`}
                      onClick={() => setDeleting(school)}
                    >
                      {t("Schools.delete")}
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pager {...paged.pager} />
      {deleting && !deleting.can_be_deleted && deleting.is_active && (
        <ConfirmDialog
          title={t("Schools.cannotDelete")}
          text={t("Schools.archiveText", { name: schoolName(deleting, locale) })}
          confirm={t("Schools.archive")}
          onClose={() => setDeleting(null)}
          onConfirm={async () => {
            const { code, name_ru, name_ky, address, place_id } = deleting;
            await apiFetch(`/admin/schools/${deleting.id}`, {
              method: "PUT",
              body: { code, name_ru, name_ky, address, place_id, is_active: false },
            });
            setDeleting(null);
            schools.reload();
          }}
        />
      )}
      {deleting && !deleting.can_be_deleted && !deleting.is_active && (
        <Dialog title={t("Schools.cannotDelete")} onClose={() => setDeleting(null)}>
          <p>{t("Schools.archivedText", { name: schoolName(deleting, locale) })}</p>
          <button type="button" className="secondary" onClick={() => setDeleting(null)}>
            {t("Common.close")}
          </button>
        </Dialog>
      )}
      {deleting?.can_be_deleted && (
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
          key={editing === "new" ? "new" : editing.id}
          places={places}
          schools={schools.data ?? []}
          onEdit={setEditing}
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

type Props = {
  places: Place[];
  schools: School[];
  school: School | null;
  onEdit: (school: School) => void;
  onClose: () => void;
  onSaved: () => void;
};

function SchoolDialog({ places, schools, school, onEdit, onClose, onSaved }: Props) {
  const t = useTranslations();
  const locale = useLocale();
  const [street, setStreet] = useState(school?.address ?? "");
  const oblasts = places.filter((item) => !item.parent_id);
  // With one oblast there is nothing to choose, so it is filled in.
  const [place, setPlace] = useState(
    school?.place_id ?? (oblasts.length === 1 ? oblasts[0]!.id : ""),
  );
  // Most schools are already here, so a new one is offered only after those of the same place.
  const [knownId, setKnownId] = useState("");
  const within = (id: string) =>
    !school && pathTo(places, id).length > 1
      ? schools
          .filter((item) => isWithin(places, item, id))
          .sort((a, b) => schoolName(a, locale).localeCompare(schoolName(b, locale), locale))
      : [];
  const here = within(place);
  const known = here.find((item) => item.id === knownId);
  const shown = school ?? known;

  function choose(item: School | undefined) {
    setKnownId(item?.id ?? "");
    setStreet(item?.address ?? (known ? "" : street));
  }

  function choosePlace(id: string) {
    setPlace(id);
    const found = within(id);
    choose(found.length === 1 ? found[0] : found.find((item) => item.id === knownId));
  }

  return (
    <Dialog title={school ? t("Schools.edit") : t("Schools.add")} onClose={onClose}>
      <Form
        submit={known ? t("Schools.editThis") : t("Common.save")}
        onSubmit={async ({ is_active, ...values }) => {
          if (known) return onEdit(known);
          await apiFetch(school ? `/admin/schools/${school.id}` : "/admin/schools", {
            method: school ? "PUT" : "POST",
            body: { ...values, place_id: place || null, is_active: !school || is_active === "on" },
          });
          onSaved();
        }}
        actions={
          <button type="button" className="secondary" onClick={onClose}>
            {t("Common.cancel")}
          </button>
        }
      >
        <PlaceSelect places={places} value={place} onChange={choosePlace} />
        {here.length > 0 && (
          <Select
            label={t("Fields.school")}
            value={known?.id ?? ""}
            onChange={(event) => {
              const id = event.currentTarget.value;
              choose(here.find((item) => item.id === id));
            }}
          >
            <option value="">{t("Schools.new")}</option>
            {here.map((item) => (
              <option key={item.id} value={item.id}>
                {schoolName(item, locale)}
              </option>
            ))}
          </Select>
        )}
        {known && <p role="status">{t("Schools.known")}</p>}
        <Field
          name="address"
          label={t("Schools.address")}
          hint={known ? undefined : t("Schools.addressHint")}
          readOnly={!!known}
          value={street}
          onChange={(event) => setStreet(event.currentTarget.value)}
          maxLength={500}
        />
        <FullAddress>{fullAddress(places, known?.place_id ?? place, street, locale)}</FullAddress>
        <Field
          key={`ru-${known?.id}`}
          name="name_ru"
          readOnly={!!known}
          label={t("Schools.nameRu")}
          defaultValue={shown?.name_ru}
          maxLength={255}
          required
        />
        <Field
          key={`ky-${known?.id}`}
          name="name_ky"
          readOnly={!!known}
          label={t("Schools.nameKy")}
          defaultValue={shown?.name_ky}
          maxLength={255}
          required
        />
        <Field
          key={`code-${known?.id}`}
          name="code"
          readOnly={!!known}
          label={t("Schools.code")}
          defaultValue={shown?.code}
          maxLength={32}
          required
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
