"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { apiFetch } from "@/lib/api";
import { ErrorMessage, useAction } from "../form";
import { Message } from "@/components/message";

/** `path` is the assignment's address in the API. The server decides whom to remind. */
export function RemindButton({ path }: { path: string }) {
  const t = useTranslations("School");
  const [count, setCount] = useState<number | null>(null);
  const { busy, error, run } = useAction();
  return (
    <>
      <div className="actions">
        <button
          type="button"
          disabled={busy}
          onClick={() =>
            run(async () => {
              const { reminded } = await apiFetch<{ reminded: number }>(`${path}/remind`, {
                method: "POST",
              });
              setCount(reminded);
            })
          }
        >
          {t("remind")}
        </button>
      </div>
      <ErrorMessage error={error} />
      {count !== null && !error && (
        <Message tone={count ? "ok" : "info"}>{t("reminded", { count })}</Message>
      )}
    </>
  );
}
