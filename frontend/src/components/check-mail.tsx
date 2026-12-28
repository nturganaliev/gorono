"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { apiFetch } from "@/lib/api";
import { ErrorMessage, useAction } from "./form";

export function CheckMail({ email, path }: { email: string; path: string }) {
  const t = useTranslations("CheckMail");
  const [resent, setResent] = useState(false);
  const { busy, error, run } = useAction();

  return (
    <div className="narrow">
      <h1>{t("title")}</h1>
      <p className="lead">{t("text")}</p>
      <p>{email}</p>
      <ErrorMessage error={error} />
      {resent && <p role="status">{t("resent")}</p>}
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
      </button>
    </div>
  );
}
