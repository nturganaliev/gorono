"use client";

import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { Dialog } from "@/components/dialog";
import { Form } from "@/components/form";
import { apiFetch } from "@/lib/api";
import { fullName, type User } from "@/lib/types";
import { Message } from "@/components/message";

export type Way = "password" | "link";

type Props = { user: User; onClose: () => void; onLinkSent: () => void };

/** Has never shown that they read this mailbox, so the link is an invitation. */
export const getsInvitation = (user: User) => user.is_invited || user.status === "EMAIL_UNVERIFIED";

/** A password to pass on, or a link by email. Another administrator can only get the link. */
export function ResetDialog({ user, onClose, onLinkSent }: Props) {
  const t = useTranslations();
  const isAdmin = user.membership?.role === "GORONO_ADMIN";
  const [way, setWay] = useState<Way>(isAdmin ? "link" : "password");
  const [change, setChange] = useState(true);
  const [password, setPassword] = useState<string>();
  const name = fullName(user);
  const invited = getsInvitation(user);
  const waiting = user.status !== "ACTIVE";

  if (password) {
    return (
      <PasswordShown
        name={name}
        email={user.email}
        password={password}
        change={change}
        onClose={onClose}
      />
    );
  }

  return (
    <Dialog title={t("Users.resetPassword")} onClose={onClose}>
      <Form
        submit={t(way === "link" ? "Users.sendLink" : "Users.makePassword")}
        onSubmit={async () => {
          const path = `/admin/users/${user.id}`;
          if (way === "link") {
            await apiFetch(`${path}/${invited ? "invite" : "password-reset"}`, {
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
        {waiting && <p>{t("Users.resetLetsIn")}</p>}
        {isAdmin ? (
          <p>{t("Users.resetAdminNote")}</p>
        ) : (
          <WayField
            way={way}
            setWay={setWay}
            linkText={user.is_invited ? "invite" : invited ? "sendInvitation" : "way_link"}
          />
        )}
        {way === "password" ? (
          <>
            <ChangeField change={change} setChange={setChange} />
            {!waiting && <p>{t(invited ? "Users.temporaryInvited" : "Users.temporaryText")}</p>}
          </>
        ) : (
          <p>{t(invited ? "Users.inviteText" : "Users.resetPasswordText", { name })}</p>
        )}
      </Form>
    </Dialog>
  );
}

type WayProps = {
  way: Way;
  setWay: (way: Way) => void;
  linkText: "invite" | "way_link" | "sendInvitation";
};

export function WayField({ way, setWay, linkText }: WayProps) {
  const t = useTranslations("Users");
  return (
    <fieldset>
      <legend>{t("resetWay")}</legend>
      {(["password", "link"] as const).map((value) => (
        <label className="checkbox" key={value}>
          <input type="radio" name="way" checked={way === value} onChange={() => setWay(value)} />
          {t(value === "link" ? linkText : "way_password")}
        </label>
      ))}
    </fieldset>
  );
}

type ChangeProps = { change: boolean; setChange: (change: boolean) => void };

export function ChangeField({ change, setChange }: ChangeProps) {
  const t = useTranslations("Users");
  return (
    <>
      <label className="checkbox">
        <input
          type="checkbox"
          checked={change}
          onChange={(event) => setChange(event.currentTarget.checked)}
        />
        {t("changeAtLogin")}
      </label>
      {!change && <Message tone="warn">{t("keptWarning")}</Message>}
    </>
  );
}

type ShownProps = {
  name: string;
  email: string;
  password: string;
  change: boolean;
  onClose: () => void;
};

export function PasswordShown({ name, email, password, change, onClose }: ShownProps) {
  const t = useTranslations();
  return (
    <Dialog title={t("Users.temporaryTitle")} onClose={onClose}>
      <p>{t(change ? "Users.temporaryReady" : "Users.temporaryReadyKept", { name })}</p>
      <MessageToSend
        text={t("Users.temporaryMessage", { site: window.location.origin, email, password })}
      />
      <p>{t("Users.temporaryOnce")}</p>
      <button type="button" className="secondary" onClick={onClose}>
        {t("Common.close")}
      </button>
    </Dialog>
  );
}

function MessageToSend({ text }: { text: string }) {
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
      {copied && <Message tone="ok">{t("copied")}</Message>}
    </div>
  );
}
