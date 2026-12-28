"use client";

import { useTranslations } from "next-intl";
import { useEffect } from "react";

/** Asks before unsaved work is lost by closing the page or following a link in it. */
export function useLeaveWarning(unsaved: boolean) {
  const t = useTranslations("Common");
  const question = t("leave");

  useEffect(() => {
    if (!unsaved) return;
    const onUnload = (event: BeforeUnloadEvent) => event.preventDefault();
    const onClick = (event: MouseEvent) => {
      const link = event.target instanceof Element ? event.target.closest("a") : null;
      const stays = !link || link.target === "_blank" || link.getAttribute("href")?.startsWith("#");
      if (stays || event.ctrlKey || event.metaKey || event.shiftKey) return;
      if (window.confirm(question)) return;
      event.preventDefault();
      event.stopPropagation();
    };
    window.addEventListener("beforeunload", onUnload);
    // Capturing: before the router's own handler sees the click.
    document.addEventListener("click", onClick, true);
    return () => {
      window.removeEventListener("beforeunload", onUnload);
      document.removeEventListener("click", onClick, true);
    };
  }, [unsaved, question]);
}
