"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { useAuth, useSignedInUser } from "@/components/auth-provider";
import { ChangePassword } from "@/components/change-password";
import { Dialog } from "@/components/dialog";
import { Form, Select } from "@/components/form";
import { AboutCode, CodeField } from "@/components/second-step";
import { OwnDetailsDialog } from "@/components/users/own-details";
import { Link, useRouter } from "@/i18n/navigation";
import { LANGUAGE_NAMES, routing } from "@/i18n/routing";
import { apiFetch } from "@/lib/api";
import { fullName, schoolName, type User } from "@/lib/types";
import { toast } from "@/components/toasts";

export default function AccountPage() {
  const t = useTranslations();
  const locale = useLocale();
  const user = useSignedInUser();
  if (!user) return <p role="status">{t("App.loading")}</p>;
  const { membership } = user;
  return (
    <>
      <h1>{t("Account.title")}</h1>
      <dl>
        <dt>{t("Users.name")}</dt>
        <dd>{fullName(user)}</dd>
        <dt>{t("Fields.email")}</dt>
        <dd>{user.email}</dd>
        {membership && (
          <>
            <dt>{t("Fields.role")}</dt>
            <dd>{t(`Roles.${membership.role}`)}</dd>
          </>
        )}
        {membership?.school && (
          <>
            <dt>{t("Fields.school")}</dt>
            <dd>{schoolName(membership.school, locale)}</dd>
          </>
        )}
      </dl>
      {user.status === "ACTIVE" ? <Details user={user} /> : <p>{t("Account.waitingNote")}</p>}
      {user.status === "ACTIVE" && <PhoneCode user={user} />}
      <Language user={user} />
      <Password />
    </>
  );
}

function Details({ user }: { user: User }) {
  const t = useTranslations();
  const [editing, setEditing] = useState(false);
  return (
    <>
      <button type="button" onClick={() => setEditing(true)}>
        {t("Account.edit")}
      </button>
      {editing && (
        <OwnDetailsDialog
          user={user}
          onClose={() => setEditing(false)}
          onSaved={(saved) => {
            const moved = saved.email !== user.email;
            toast(moved ? "ownEmail" : "ownSaved", { email: saved.email });
            setEditing(false);
          }}
        />
      )}
    </>
  );
}

function Language({ user }: { user: User }) {
  const t = useTranslations();
  const { update } = useAuth();
  const router = useRouter();
  return (
    <section className="status narrow">
      <h2>{t("Account.language")}</h2>
      <p>{t("Account.languageText")}</p>
      <Form
        submit={t("Common.save")}
        onSubmit={async ({ locale }) => {
          const saved = await apiFetch<User>("/auth/me/language", {
            method: "PUT",
            body: { locale },
          });
          update(saved);
          toast("language");
          router.replace("/account", { locale: saved.preferred_locale });
        }}
      >
        <Select
          name="locale"
          label={t("Account.languageLabel")}
          defaultValue={user.preferred_locale}
        >
          {routing.locales.map((value) => (
            <option key={value} value={value}>
              {LANGUAGE_NAMES[value]}
            </option>
          ))}
        </Select>
      </Form>
    </section>
  );
}

function PhoneCode({ user }: { user: User }) {
  const t = useTranslations();
  const { update } = useAuth();
  const [asking, setAsking] = useState(false);
  const on = user.asks_second_step;
  return (
    <section className="status narrow">
      <h2>{t("Settings.secondStep")}</h2>
      <p role="status">{t(on ? "Account.codeOn" : "Account.codeOff")}</p>
      <AboutCode />
      {user.second_step_locked && (
        <p>
          {t("Account.codeLocked")} <Link href="/admin/settings">{t("Nav.settings")}</Link>
        </p>
      )}
      <div className="actions">
        <Link href="/second-step" className={on ? "button secondary" : "button"}>
          {t(on ? "SecondStep.replace" : "Settings.turnOn")}
        </Link>
        {on && !user.second_step_locked && (
          <button type="button" className="secondary" onClick={() => setAsking(true)}>
            {t("Settings.turnOff")}
          </button>
        )}
      </div>
      {asking && (
        <Dialog title={t("Settings.offQuestion")} onClose={() => setAsking(false)}>
          <Form
            submit={t("Settings.turnOff")}
            onSubmit={async ({ code }) => {
              const path = "/auth/second-step/off";
              update(await apiFetch<User>(path, { method: "POST", body: { code } }));
              toast("codeOff");
              setAsking(false);
            }}
            actions={
              <button type="button" className="secondary" onClick={() => setAsking(false)}>
                {t("Common.cancel")}
              </button>
            }
          >
            <p>{t("Account.codeOffText")}</p>
            <CodeField label={t("SecondStep.code")} hint={t("SecondStep.codeHint")} />
          </Form>
        </Dialog>
      )}
    </section>
  );
}

function Password() {
  const t = useTranslations();
  const [changes, setChanges] = useState(0);
  return (
    <section className="status narrow">
      <h2>{t("Account.password")}</h2>
      <p>{t("Account.passwordText")}</p>
      {/* The key empties the fields after a change. */}
      <ChangePassword
        key={changes}
        onDone={() => {
          setChanges(changes + 1);
          toast("password");
        }}
      />
    </section>
  );
}
