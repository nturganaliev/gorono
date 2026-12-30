"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { Link } from "@/i18n/navigation";
import { apiFetch } from "@/lib/api";
import { HomeLink } from "./auth-links";
import { ErrorMessage, useAction } from "./form";
import { Message } from "@/components/message";

type Props = {
  email: string;
  path: string;
  /** Given by the login page itself, where a link to it would change nothing. */
  onLogin?: () => void;
};

export function CheckMail({ email, path, onLogin }: Props) {
  const t = useTranslations("CheckMail");
  const [resent, setResent] = useState(false);
  const { busy, error, run } = useAction();

  return (
    <div className="narrow">
      <h1>{t("title")}</h1>
      <p className="lead">{t("text")}</p>
      <p>{email}</p>
      <ErrorMessage error={error} />
      {resent && <Message tone="ok">{t("resent")}</Message>}
      <button
        type="button"
        className="secondary"
        disabled={busy}
        onClick={() =>
          run(async () => {
            setResent(false);
            await apiFetch(path, { method: "POST", body: { email } });
            setResent(true);
          })
        }
      >
        {t("resend")}
      </button>{" "}
      <Link href="/login" className="button" onClick={onLogin}>
        {t("toLogin")}
      </Link>
      <HomeLink />
    </div>
  );
}
