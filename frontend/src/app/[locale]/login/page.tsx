"use client";

import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { Suspense, useState } from "react";
import { HomeLink } from "@/components/auth-links";
import { innerPath, useAuth, useLeaveWhenSignedIn } from "@/components/auth-provider";
import { CheckMail } from "@/components/check-mail";
import { Field, Form } from "@/components/form";
import { CodeField } from "@/components/second-step";
import { Link, useRouter } from "@/i18n/navigation";
import { ApiError, apiFetch } from "@/lib/api";
import type { Session } from "@/lib/types";
import { Message } from "@/components/message";

const NOTICES = { register: "Login.registered", reset: "Reset.done" } as const;

export default function LoginPage() {
  // The address is known only in the browser, and the build prepares this page without it.
  return (
    <Suspense>
      <Login />
    </Suspense>
  );
}

function Login() {
  const t = useTranslations();
  const { accept } = useAuth();
  const address = useSearchParams();
  const next = innerPath(address.get("next"));
  const after = address.get("after");
  useLeaveWhenSignedIn(next);
  const router = useRouter();
  const [needsCode, setNeedsCode] = useState(false);
  const [unverified, setUnverified] = useState<string | null>(null);
  if (unverified) {
    return (
      <CheckMail
        email={unverified}
        path="/auth/resend-verification"
        onLogin={() => setUnverified(null)}
      />
    );
  }

  return (
    <div className="narrow">
      <h1>{t("Login.title")}</h1>
      {(after === "register" || after === "reset") && (
        <Message tone="ok">{t(NOTICES[after])}</Message>
      )}
      <Form
        submit={t("Login.submit")}
        onSubmit={async (values) => {
          try {
            accept(await apiFetch<Session>("/auth/login", { method: "POST", body: values }));
          } catch (error) {
            const code = error instanceof ApiError && error.code;
            if (code === "email_unverified") setUnverified(values.email ?? "");
            else if (code === "second_step_required" && !needsCode) setNeedsCode(true);
            else throw error;
            return;
          }
          router.push(next);
        }}
      >
        <Field
          name="email"
          type="email"
          autoComplete="username"
          label={t("Fields.email")}
          required
        />
        <Field
          name="password"
          type="password"
          autoComplete="current-password"
          label={t("Fields.password")}
          required
        />
        {needsCode && <CodeField label={t("SecondStep.code")} hint={t("SecondStep.codeHint")} />}
      </Form>
      <p>
        <Link href="/forgot-password">{t("Login.forgot")}</Link>
      </p>
      <p>
        {t("Login.noAccount")} <Link href="/register">{t("Nav.register")}</Link>
      </p>
      <HomeLink />
    </div>
  );
}
