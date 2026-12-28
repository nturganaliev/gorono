"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Dialog } from "@/components/dialog";
import { Field, Form, Select } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { LANGUAGE_NAMES, routing } from "@/i18n/routing";
import { apiFetch } from "@/lib/api";
import {
  hasSchool,
  RESPONDENT_ROLES,
  ROLES,
  schoolName,
  type Role,
  type School,
  type User,
} from "@/lib/types";
import { useApi } from "@/lib/use-api";

type ConfirmProps = {
  title: string;
  text: string;
  confirm: string;
  onClose: () => void;
  onConfirm: () => Promise<void>;
};

export function ConfirmDialog({ title, text, confirm, onClose, onConfirm }: ConfirmProps) {
  const t = useTranslations("Common");
  return (
    <Dialog title={title} onClose={onClose}>
      <Form
        submit={confirm}
        onSubmit={onConfirm}
        actions={
          <button type="button" className="secondary" onClick={onClose}>
            {t("cancel")}
          </button>
        }
      >
        <p>{text}</p>
      </Form>
    </Dialog>
  );
}

type EditProps = { user: User; onClose: () => void; onSaved: (user: User) => void };

/** Name, email, role and school. The API audits them apart; saving twice changes nothing. */
export function EditDialog({ user, onClose, onSaved }: EditProps) {
  const t = useTranslations();
  const schools = useApi<School[]>("/admin/schools");
  const [role, setRole] = useState<Role>(user.membership?.role ?? "TEACHER");
  const isAdmin = user.membership?.role === "GORONO_ADMIN";
  const currentId = user.membership?.school?.id;

  return (
    <Dialog title={t("Users.change")} onClose={onClose}>
      {!schools.data ? (
        <LoadState error={schools.error} reload={schools.reload} />
      ) : (
        <Form
          submit={t("Common.save")}
          onSubmit={async ({ school_id = null, ...details }: Record<string, string | null>) => {
            const path = `/admin/users/${user.id}`;
            const saved = await apiFetch<User>(`${path}/details`, {
              method: "PUT",
              body: { email: user.email, ...details },
            });
            await apiFetch(`${path}/membership`, { method: "PUT", body: { role, school_id } });
            onSaved(saved);
          }}
          actions={
            <button type="button" className="secondary" onClick={onClose}>
              {t("Common.cancel")}
            </button>
          }
        >
          <Field
            name="last_name"
            label={t("Fields.lastName")}
            defaultValue={user.last_name}
            maxLength={100}
            required
          />
          <Field
            name="first_name"
            label={t("Fields.firstName")}
            defaultValue={user.first_name}
            maxLength={100}
            required
          />
          <Field
            name="middle_name"
            label={t("Fields.middleName")}
            defaultValue={user.middle_name}
            maxLength={100}
          />
          <RoleAndSchool
            roles={ROLES}
            schools={schools.data}
            role={role}
            setRole={setRole}
            currentId={currentId}
          />
          <Field
            name="email"
            type="email"
            label={t("Fields.email")}
            hint={t(isAdmin ? "Users.adminEmailHint" : "Users.newEmailHint")}
            defaultValue={user.email}
            disabled={isAdmin}
            required
          />
        </Form>
      )}
    </Dialog>
  );
}

type RoleAndSchoolProps = {
  roles: Role[];
  schools: School[];
  role: Role;
  setRole: (role: Role) => void;
  currentId?: string;
};

function RoleAndSchool({ roles, schools, role, setRole, currentId }: RoleAndSchoolProps) {
  const t = useTranslations();
  const locale = useLocale();
  return (
    <>
      <Select
        label={t("Fields.role")}
        value={role}
        onChange={(event) => setRole(event.currentTarget.value as Role)}
      >
        {roles.map((value) => (
          <option key={value} value={value}>
            {t(`Roles.${value}`)}
          </option>
        ))}
      </Select>
      {hasSchool(role) && (
        <Select
          name="school_id"
          label={t("Fields.school")}
          defaultValue={currentId ?? ""}
          required
        >
          <option value="" disabled>
            {t("Fields.choose")}
          </option>
          {schools
            .filter((school) => school.is_active || school.id === currentId)
            .map((school) => (
              <option key={school.id} value={school.id}>
                {schoolName(school, locale)}
              </option>
            ))}
        </Select>
      )}
    </>
  );
}

type InviteProps = { onClose: () => void; onSaved: (email: string) => void };

export function InviteDialog({ onClose, onSaved }: InviteProps) {
  const t = useTranslations();
  const locale = useLocale();
  const schools = useApi<School[]>("/admin/schools");
  const [role, setRole] = useState<Role>("TEACHER");

  return (
    <Dialog title={t("Users.add")} onClose={onClose}>
      {!schools.data ? (
        <LoadState error={schools.error} reload={schools.reload} />
      ) : (
        <Form
          submit={t("Users.sendInvitation")}
          onSubmit={async (values) => {
            const user = await apiFetch<User>("/admin/users", {
              method: "POST",
              body: { ...values, role, school_id: values.school_id ?? null },
            });
            onSaved(user.email);
          }}
          actions={
            <button type="button" className="secondary" onClick={onClose}>
              {t("Common.cancel")}
            </button>
          }
        >
          <Field name="last_name" label={t("Fields.lastName")} maxLength={100} required />
          <Field name="first_name" label={t("Fields.firstName")} maxLength={100} required />
          <Field name="middle_name" label={t("Fields.middleName")} maxLength={100} />
          <RoleAndSchool
            roles={RESPONDENT_ROLES}
            schools={schools.data}
            role={role}
            setRole={setRole}
          />
          <Field
            name="email"
            type="email"
            label={t("Fields.email")}
            hint={t("Users.emailHint")}
            required
          />
          <Select name="locale" label={t("Users.emailLanguage")} defaultValue={locale}>
            {routing.locales.map((value) => (
              <option key={value} value={value}>
                {LANGUAGE_NAMES[value]}
              </option>
            ))}
          </Select>
        </Form>
      )}
    </Dialog>
  );
}
