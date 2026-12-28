"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Dialog } from "@/components/dialog";
import { Field, Form, Select } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { LANGUAGE_NAMES, routing } from "@/i18n/routing";
import { apiFetch } from "@/lib/api";
import {
  fullName,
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

type MembershipProps = { user: User; onClose: () => void; onSaved: () => void };

export function MembershipDialog({ user, onClose, onSaved }: MembershipProps) {
  const t = useTranslations();
  const schools = useApi<School[]>("/admin/schools");
  const [role, setRole] = useState<Role>(user.membership?.role ?? "TEACHER");
  const currentId = user.membership?.school?.id;

  return (
    <Dialog title={t("Users.changeTitle")} onClose={onClose}>
      <p>{fullName(user)}</p>
      {!schools.data ? (
        <LoadState error={schools.error} reload={schools.reload} />
      ) : (
        <Form
          submit={t("Common.save")}
          onSubmit={async (values) => {
            await apiFetch(`/admin/users/${user.id}/membership`, {
              method: "PUT",
              body: { role, school_id: values.school_id ?? null },
            });
            onSaved();
          }}
          actions={
            <button type="button" className="secondary" onClick={onClose}>
              {t("Common.cancel")}
            </button>
          }
        >
          <RoleAndSchool roles={ROLES} schools={schools.data} role={role} setRole={setRole} currentId={currentId} />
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

type DetailsProps = { user: User; onClose: () => void; onSaved: (user: User) => void };

export function DetailsDialog({ user, onClose, onSaved }: DetailsProps) {
  const t = useTranslations();
  const isAdmin = user.membership?.role === "GORONO_ADMIN";
  return (
    <Dialog title={t("Users.detailsTitle")} onClose={onClose}>
      <Form
        submit={t("Common.save")}
        onSubmit={async (values) =>
          onSaved(
            await apiFetch<User>(`/admin/users/${user.id}/details`, {
              method: "PUT",
              body: { email: user.email, ...values },
            }),
          )
        }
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
    </Dialog>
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
