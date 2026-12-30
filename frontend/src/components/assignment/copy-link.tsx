"use client";

import { useTranslations } from "next-intl";
import { useRef } from "react";
import { toast } from "../toasts";

/** An address to pass on. */
export function CopyLink({ url }: { url: string }) {
  const t = useTranslations("Assign");
  const ref = useRef<HTMLInputElement>(null);

  async function copy() {
    ref.current?.select();
    try {
      await navigator.clipboard.writeText(url);
    } catch {
      // Without HTTPS browsers offer no clipboard, only this older way.
      if (!document.execCommand("copy")) return;
    }
    toast("linkCopied");
  }

  return (
    <div className="copy-link">
      <input ref={ref} readOnly value={url} aria-label={t("publicLink")} />
      <button type="button" className="secondary small" onClick={copy}>
        {t("copyLink")}
      </button>
    </div>
  );
}
