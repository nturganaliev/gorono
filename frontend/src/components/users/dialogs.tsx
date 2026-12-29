"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Dialog } from "@/components/dialog";
import { Field, Form, Select } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { SchoolPicker } from "@/components/place-select";
import { LANGUAGE_NAMES, routing } from "@/i18n/routing";
import { apiFetch } from "@/lib/api";
import { hasSchool, ROLES, type Role, type School, type User } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { ChangeField, PasswordShown, WayField, type Way } from "./reset-dialog";

type EditProps = { user: User; onClose: () => void; onSaved: (user: User) => void };

/** Name, email, role and school. The API audits them apart; saving twice changes nothing. */
export function EditDialog({ user, onClose, onSaved }: EditProps) {
  const t = useTranslations();
  const schools = useApi<School[]>("/admin/schools");
  const [role, setRole] = useState<Role>(user.membership?.role ?? "TEACHER");
  const isAdmin = user.membership?.role === "GORONO_ADMIN";
  const currentId = user.membership?.school?.id;
  const settings = useApi<{ second_step_required: boolean }>("/admin/settings");
  // The setting for all administrators decides about them.
  const forAll = role === "GORONO_ADMIN" && settings.data?.second_step_required !== false;
  const [code, setCode] = useState(user.second_step_on);
  // Another administrator's phone cannot be taken away, or one stolen account would open the rest.
  const theirs = isAdmin && user.second_step_on && user.mfa_enabled;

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
            if (code !== user.second_step_on) {
              await apiFetch(`${path}/second-step`, { method: "PUT", body: { on: code } });
            }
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
          {role === "GORONO_ADMIN" && !isAdmin && <p role="alert">{t("Users.newAdminNote")}</p>}
          <fieldset>
            <legend>{t("Settings.secondStep")}</legend>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={forAll || code}
                disabled={forAll || theirs}
                onChange={(event) => setCode(event.currentTarget.checked)}
              />
              {t("Users.askCode")}
            </label>
            <small>
              {t(user.mfa_enabled ? "Users.phoneConnected" : "Users.phoneMissing")}{" "}
              {t(forAll ? "Users.codeForAll" : theirs ? "Users.codeTheirs" : "Users.codeNote")}
            </small>
          </fieldset>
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
        <SchoolPicker
          schools={schools.filter((school) => school.is_active || school.id === currentId)}
          currentId={currentId}
        />
      )}
    </>
  );
}

type InviteProps = {
  onClose: () => void;
  /** Without an address when nothing was sent. */
  onSaved: (invited?: string) => void;
};

export function InviteDialog({ onClose, onSaved }: InviteProps) {
  const t = useTranslations();
  const locale = useLocale();
  const schools = useApi<School[]>("/admin/schools");
  const [role, setRole] = useState<Role>("TEACHER");
  const [way, setWay] = useState<Way>("password");
  const [keep, setKeep] = useState(false);
  const isAdmin = role === "GORONO_ADMIN";
  const change = !keep;
  const [made, setMade] = useState<{ name: string; email: string; password: string }>();

  if (made) return <PasswordShown {...made} change={change} onClose={() => onSaved()} />;

  return (
    <Dialog title={t("Users.add")} onClose={onClose}>
      {!schools.data ? (
        <LoadState error={schools.error} reload={schools.reload} />
      ) : (
        <Form
          submit={t(way === "link" ? "Users.sendInvitation" : "Users.addWithPassword")}
          onSubmit={async (values) => {
            delete values.way; // only decides where to send the rest
            const body = { ...values, role, school_id: values.school_id ?? null };
            if (way === "link") {
              const user = await apiFetch<User>("/admin/users", { method: "POST", body });
              onSaved(user.email);
              return;
            }
            const { password } = await apiFetch<{ password: string }>(
              "/admin/users/with-password",
              { method: "POST", body: { ...body, change_at_login: change } },
            );
            const { last_name = "", first_name = "", email = "" } = values;
            setMade({ name: `${last_name} ${first_name}`, email, password });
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
          <RoleAndSchool roles={ROLES} schools={schools.data} role={role} setRole={setRole} />
          <Field
            name="email"
            type="email"
            label={t("Fields.email")}
            hint={t(way === "link" ? "Users.emailHint" : "Users.newEmailHint")}
            required
          />
          <Select name="locale" label={t("Users.emailLanguage")} defaultValue={locale}>
            {routing.locales.map((value) => (
              <option key={value} value={value}>
                {LANGUAGE_NAMES[value]}
              </option>
            ))}
          </Select>
          {isAdmin && <p role="alert">{t("Users.newAdminNote")}</p>}
          <WayField way={way} setWay={setWay} linkText="sendInvitation" />
          {way === "password" ? (
            <ChangeField change={change} setChange={(value) => setKeep(!value)} />
          ) : (
            <p>{t("Users.invitationNote")}</p>
          )}
        </Form>
      )}
    </Dialog>
  );
}
