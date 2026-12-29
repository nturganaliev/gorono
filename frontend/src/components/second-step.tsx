"use client";

import { useTranslations } from "next-intl";
import Image from "next/image";
import { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { ErrorMessage, Field, Form, useAction } from "@/components/form";
import { apiFetch } from "@/lib/api";
import type { Session, User } from "@/lib/types";

type Setup = { secret: string; image: string };
type Done = Session & { recovery_codes: string[] };

export function CodeField({ label, hint }: { label: string; hint?: string }) {
  return (
    <Field
      name="code"
      autoComplete="one-time-code"
      autoCapitalize="off"
      spellCheck={false}
      maxLength={32}
      label={label}
      hint={hint}
      autoFocus
      required
    />
  );
}

/** Connects a phone app. Someone who already has one proves it first. */
export function SecondStep({ user, onDone }: { user: User; onDone?: () => void }) {
  const t = useTranslations("SecondStep");
  const { accept } = useAuth();
  const { busy, error, run } = useAction();
  const [replacing] = useState(user.mfa_enabled);
  const [setup, setSetup] = useState<Setup>();
  const [done, setDone] = useState<Done>();

  const start = async (code?: string) =>
    setSetup(await apiFetch<Setup>("/auth/second-step/setup", { method: "POST", body: { code } }));

  if (done) {
    return (
      <div className="narrow">
        <h1>{t("codesTitle")}</h1>
        <p>{t("codesText")}</p>
        <ul className="recovery-codes">
          {done.recovery_codes.map((code) => (
            <li key={code}>
              <code>{code}</code>
            </li>
          ))}
        </ul>
        <button
          type="button"
          onClick={() => {
            accept(done);
            onDone?.();
          }}
        >
          {t("saved")}
        </button>
      </div>
    );
  }

  if (setup) {
    return (
      <div className="narrow">
        <h1>{t("title")}</h1>
        <ol>
          <li>{t("install")}</li>
          <li>{t("scan")}</li>
          <li>{t("enter")}</li>
        </ol>
        <Image src={setup.image} alt={t("qr")} width={240} height={240} unoptimized />
        <p>
          {t("manual")} <code className="secret">{setup.secret.match(/.{4}/g)?.join(" ")}</code>
        </p>
        <Form
          submit={t("confirm")}
          onSubmit={async (body) =>
            setDone(await apiFetch<Done>("/auth/second-step/confirm", { method: "POST", body }))
          }
        >
          <CodeField label={t("code")} />
        </Form>
      </div>
    );
  }

  return (
    <div className="narrow">
      <h1>{t("title")}</h1>
      <p>{t(replacing ? "replaceText" : user.second_step_locked ? "why" : "whyAnyone")}</p>
      {replacing ? (
        <Form submit={t("start")} onSubmit={({ code }) => start(code)}>
          <CodeField label={t("code")} hint={t("codeHint")} />
        </Form>
      ) : (
        <>
          <ErrorMessage error={error} />
          <button type="button" disabled={busy} onClick={() => run(() => start())}>
            {t("start")}
          </button>
        </>
      )}
    </div>
  );
}
