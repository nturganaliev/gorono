"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { Dialog } from "@/components/dialog";
import { Field, Form } from "@/components/form";
import { apiFetch } from "@/lib/api";
import type { User } from "@/lib/types";

type Props = { user: User; onClose: () => void; onSaved: (user: User) => void };

/** One's own name and email. The API asks for the password when the email is a new one. */
export function OwnDetailsDialog({ user, onClose, onSaved }: Props) {
  const t = useTranslations();
  const { update } = useAuth();
  const [email, setEmail] = useState(user.email);
  const moved = email.trim().toLowerCase() !== user.email;
  const isAdmin = user.membership?.role === "GORONO_ADMIN";
  return (
    <Dialog title={t("Account.edit")} onClose={onClose}>
      <Form
        submit={t("Common.save")}
        onSubmit={async (body) => {
          const saved = await apiFetch<User>("/auth/me/details", { method: "PUT", body });
          update(saved);
          onSaved(saved);
        }}
        actions={
          <button type="button" className="secondary" onClick={onClose}>
            {t("Common.cancel")}
          </button>
        }
      >
        <NameFields user={user} />
        <Field
          name="email"
          type="email"
          label={t("Fields.email")}
          hint={t("Account.emailHint")}
          value={email}
          onChange={(event) => setEmail(event.currentTarget.value)}
          required
        />
        {moved && (
          <Field
            name="current_password"
            type="password"
            autoComplete="current-password"
            label={t("Account.current")}
            hint={t("Account.emailPassword")}
            maxLength={128}
            required
          />
        )}
        <p>{t(isAdmin ? "Account.adminPosition" : "Account.positionNote")}</p>
      </Form>
    </Dialog>
  );
}

export function NameFields({ user }: { user: User }) {
  const t = useTranslations("Fields");
  return (
    <>
      <Field
        name="last_name"
        label={t("lastName")}
        defaultValue={user.last_name}
        maxLength={100}
        required
      />
      <Field
        name="first_name"
        label={t("firstName")}
        defaultValue={user.first_name}
        maxLength={100}
        required
      />
      <Field
        name="middle_name"
        label={t("middleName")}
        defaultValue={user.middle_name}
        maxLength={100}
      />
    </>
  );
}
