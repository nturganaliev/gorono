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

type CodeProps = { label: string; hint?: string; autoFocus?: boolean };

export function CodeField({ label, hint, autoFocus = true }: CodeProps) {
  return (
    <Field
      name="code"
      autoComplete="one-time-code"
      autoCapitalize="off"
      spellCheck={false}
      maxLength={32}
      label={label}
      hint={hint}
      autoFocus={autoFocus}
      required
    />
  );
}

/** What the code is for, and how to get it, for people who have never used one. */
export function AboutCode() {
  const t = useTranslations("SecondStep");
  return (
    <>
      <p>{t("about")}</p>
      <details>
        <summary>{t("howTitle")}</summary>
        <ol>
          {(["howStart", "install", "open", "add", "howScan", "enter", "howCodes"] as const).map(
            (step) => (
              <li key={step}>{t(step)}</li>
            ),
          )}
        </ol>
        <p>{t("howLogin")}</p>
        <p>{t("lost")}</p>
      </details>
    </>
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
        <ol className="steps">
          <li>{t("install")}</li>
          <li>{t("open")}</li>
          <li>{t("add")}</li>
          <li>
            {t("scan")}
            <Image src={setup.image} alt={t("qr")} width={240} height={240} unoptimized />
            <details>
              <summary>{t("manual")}</summary>
              <p>{t("manualText")}</p>
              <code className="secret">{setup.secret.match(/.{4}/g)?.join(" ")}</code>
            </details>
          </li>
          <li>{t("enter")}</li>
        </ol>
        <Form
          submit={t("confirm")}
          onSubmit={async (body) =>
            setDone(await apiFetch<Done>("/auth/second-step/confirm", { method: "POST", body }))
          }
        >
          {/* The cursor would scroll the page past the steps. */}
          <CodeField label={t("code")} autoFocus={false} />
        </Form>
      </div>
    );
  }

  return (
    <div className="narrow">
      <h1>{t("title")}</h1>
      {!replacing && <p>{t("about")}</p>}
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
