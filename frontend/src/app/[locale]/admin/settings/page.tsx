"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { useAuth } from "@/components/auth-provider";
import { Dialog } from "@/components/dialog";
import { Form } from "@/components/form";
import { LoadState } from "@/components/load-state";
import { AboutCode, CodeField } from "@/components/second-step";
import { apiFetch } from "@/lib/api";
import type { User } from "@/lib/types";
import { useApi } from "@/lib/use-api";
import { toast } from "@/components/toasts";

type Settings = { second_step_required: boolean };

export default function SettingsPage() {
  const t = useTranslations();
  const { update } = useAuth();
  const { data, error, reload } = useApi<Settings>("/admin/settings");
  const [asking, setAsking] = useState(false);
  const on = data?.second_step_required;

  return (
    <>
      <h1>{t("Settings.title")}</h1>
      {!data ? (
        <LoadState error={error} reload={reload} />
      ) : (
        <section className="status narrow">
          <h2>{t("Settings.secondStep")}</h2>
          <p role="status">{t(on ? "Settings.on" : "Settings.off")}</p>
          <AboutCode />
          <p>{t("Settings.scope")}</p>
          <button
            type="button"
            className={on ? "secondary" : undefined}
            onClick={() => setAsking(true)}
          >
            {t(on ? "Settings.turnOff" : "Settings.turnOn")}
          </button>
        </section>
      )}
      {asking && (
        <Dialog
          title={t(on ? "Settings.offQuestion" : "Settings.onQuestion")}
          onClose={() => setAsking(false)}
        >
          <Form
            submit={t(on ? "Settings.turnOff" : "Settings.turnOn")}
            onSubmit={async ({ code }) => {
              await apiFetch("/admin/settings/second-step", {
                method: "PUT",
                body: { required: !on, code },
              });
              setAsking(false);
              toast(on ? "codeForAllOff" : "codeForAllOn");
              reload();
              // Whoever turned it on without a phone has to connect one now.
              update(await apiFetch<User>("/auth/me"));
            }}
            actions={
              <button type="button" className="secondary" onClick={() => setAsking(false)}>
                {t("Common.cancel")}
              </button>
            }
          >
            <p>{t(on ? "Settings.offText" : "Settings.onText")}</p>
            {on && <CodeField label={t("SecondStep.code")} hint={t("SecondStep.codeHint")} />}
          </Form>
        </Dialog>
      )}
    </>
  );
}
