"use client";

import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { Dialog } from "@/components/dialog";
import { Form } from "@/components/form";
import { apiFetch } from "@/lib/api";
import { fullName, type User } from "@/lib/types";

type Props = { user: User; onClose: () => void; onLinkSent: () => void };

/** A password to pass on, or a link by email. Another administrator can only get the link. */
export function ResetDialog({ user, onClose, onLinkSent }: Props) {
  const t = useTranslations();
  const isAdmin = user.membership?.role === "GORONO_ADMIN";
  const [way, setWay] = useState<"password" | "link">(isAdmin ? "link" : "password");
  const [change, setChange] = useState(true);
  const [password, setPassword] = useState<string>();
  const name = fullName(user);

  if (password) {
    return (
      <Dialog title={t("Users.temporaryTitle")} onClose={onClose}>
        <p>{t(change ? "Users.temporaryReady" : "Users.temporaryReadyKept", { name })}</p>
        <Message
          text={t("Users.temporaryMessage", {
            site: window.location.origin,
            email: user.email,
            password,
          })}
        />
        <p>{t("Users.temporaryOnce")}</p>
        <button type="button" className="secondary" onClick={onClose}>
          {t("Common.close")}
        </button>
      </Dialog>
    );
  }

  return (
    <Dialog title={t("Users.resetPassword")} onClose={onClose}>
      <Form
        submit={t(way === "link" ? "Users.sendLink" : "Users.makePassword")}
        onSubmit={async () => {
          const path = `/admin/users/${user.id}`;
          if (way === "link") {
            await apiFetch(`${path}/${user.is_invited ? "invite" : "password-reset"}`, {
              method: "POST",
            });
            onLinkSent();
          } else {
            const made = await apiFetch<{ password: string }>(`${path}/temporary-password`, {
              method: "POST",
              body: { change_at_login: change },
            });
            setPassword(made.password);
          }
        }}
        actions={
          <button type="button" className="secondary" onClick={onClose}>
            {t("Common.cancel")}
          </button>
        }
      >
        <p>
          <strong>{name}</strong>
        </p>
        {isAdmin ? (
          <p>{t("Users.resetAdminNote")}</p>
        ) : (
          <fieldset>
            <legend>{t("Users.resetWay")}</legend>
            {(["password", "link"] as const).map((value) => (
              <label className="checkbox" key={value}>
                <input
                  type="radio"
                  name="way"
                  checked={way === value}
                  onChange={() => setWay(value)}
                />
                {t(value === "link" && user.is_invited ? "Users.invite" : `Users.way_${value}`)}
              </label>
            ))}
          </fieldset>
        )}
        {way === "password" ? (
          <>
            <label className="checkbox">
              <input
                type="checkbox"
                checked={change}
                onChange={(event) => setChange(event.currentTarget.checked)}
              />
              {t("Users.changeAtLogin")}
            </label>
            {!change && <p role="alert">{t("Users.keptWarning")}</p>}
            <p>{t(user.is_invited ? "Users.temporaryInvited" : "Users.temporaryText")}</p>
          </>
        ) : (
          <p>{t(user.is_invited ? "Users.inviteText" : "Users.resetPasswordText", { name })}</p>
        )}
      </Form>
    </Dialog>
  );
}

function Message({ text }: { text: string }) {
  const t = useTranslations("Users");
  const ref = useRef<HTMLTextAreaElement>(null);
  const [copied, setCopied] = useState(false);

  async function copy() {
    ref.current?.select();
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
    } catch {
      // Without HTTPS browsers offer no clipboard, only this older way.
      setCopied(document.execCommand("copy"));
    }
  }

  return (
    <div className="field">
      <textarea ref={ref} readOnly rows={5} value={text} aria-label={t("temporaryTitle")} />
      <button type="button" onClick={copy}>
        {t("copyMessage")}
      </button>
      {copied && <p role="status">{t("copied")}</p>}
    </div>
  );
}
