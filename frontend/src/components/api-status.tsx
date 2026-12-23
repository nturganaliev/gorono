"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { checkReadiness } from "@/lib/api";

type State = "loading" | "ok" | "error";

const probe = (): Promise<State> =>
  checkReadiness().then(
    () => "ok",
    () => "error",
  );

export function ApiStatus() {
  const t = useTranslations("Status");
  const [state, setState] = useState<State>("loading");

  useEffect(() => {
    let active = true;
    void probe().then((next) => {
      if (active) setState(next);
    });
    return () => {
      active = false;
    };
  }, []);

  async function retry() {
    setState("loading");
    setState(await probe());
  }

  return (
    <section className="status" aria-labelledby="status-title">
      <h2 id="status-title">{t("title")}</h2>
      <p role="status" data-state={state}>
        {t(state)}
      </p>
      {state === "error" && (
        <button type="button" onClick={retry}>
          {t("retry")}
        </button>
      )}
    </section>
  );
}
