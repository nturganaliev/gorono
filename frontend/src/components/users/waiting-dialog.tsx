"use client";

import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Dialog } from "@/components/dialog";
import { Form } from "@/components/form";
import { PasswordsMade } from "@/components/users/passwords-made";
import { ChangeField, WayField, type Way } from "@/components/users/reset-dialog";
import { apiFetch } from "@/lib/api";
import { query } from "@/lib/results";
import type { TemporaryPasswords } from "@/lib/types";

type Props = {
  /** The list as it is filtered now. */
  filter: Record<string, string>;
  onClose: () => void;
  onSent: (count: number) => void;
};

/** Lets in everyone in the list who was added but has not signed in yet. */
export function WaitingDialog({ filter, onClose, onSent }: Props) {
  const t = useTranslations();
  const locale = useLocale();
  const [way, setWay] = useState<Way>("password");
  const [change, setChange] = useState(true);
  const [made, setMade] = useState<TemporaryPasswords>();

  return (
    <Dialog title={t("Passwords.title")} onClose={onClose}>
      {made ? (
        <>
          <PasswordsMade made={made} />
          <button type="button" className="secondary" onClick={onClose}>
            {t("Common.close")}
          </button>
        </>
      ) : (
        <Form
          submit={t(way === "link" ? "Passwords.send" : "Passwords.make")}
          onSubmit={async () => {
            if (way === "link") {
              const path = `/admin/users/invitations${query(filter)}`;
              const sent = await apiFetch<{ invited: number }>(path, {
                method: "POST",
                slow: true,
              });
              onSent(sent.invited);
              return;
            }
            const path = `/admin/users/temporary-passwords${query({ ...filter, locale })}`;
            const body = { change_at_login: change };
            setMade(await apiFetch<TemporaryPasswords>(path, { method: "POST", body, slow: true }));
          }}
          actions={
            <button type="button" className="secondary" onClick={onClose}>
              {t("Common.cancel")}
            </button>
          }
        >
          <p>{t("Passwords.who")}</p>
          <WayField way={way} setWay={setWay} linkText="invite" />
          {way === "password" ? (
            <>
              <ChangeField change={change} setChange={setChange} />
              <p>{t("Passwords.replaced")}</p>
            </>
          ) : (
            <p>{t("Passwords.linkText")}</p>
          )}
        </Form>
      )}
    </Dialog>
  );
}
