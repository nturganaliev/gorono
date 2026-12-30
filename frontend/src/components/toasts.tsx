"use client";

import { useTranslations } from "next-intl";
import { useEffect, useSyncExternalStore } from "react";
import type messages from "../../messages/ru.json";
import { Icon } from "./icon";
import { Message } from "./message";

type Key = keyof typeof messages.Toast;
type Shown = { key: Key; values: Record<string, string | number> };

const SHOWN_MS = 10_000;

// Outside React: a page often says "done" and leaves for another one at once.
let shown: Shown | null = null;
const listeners = new Set<() => void>();

function show(next: Shown | null) {
  shown = next;
  for (const listener of listeners) listener();
}

/** Says in the corner of the window that an action has worked, and what follows from it. */
export function toast(key: Key, values: Shown["values"] = {}) {
  show({ key, values });
}

export const clearToast = () => show(null);

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

export function Toasts() {
  const t = useTranslations();
  const current = useSyncExternalStore(
    subscribe,
    () => shown,
    () => null,
  );
  useEffect(() => {
    if (!current) return;
    const timer = setTimeout(clearToast, SHOWN_MS);
    return () => clearTimeout(timer);
  }, [current]);
  return (
    <div className="toasts" aria-live="polite">
      {current && (
        <Message tone="ok">
          {t(`Toast.${current.key}` as "Toast.userSaved", current.values as { name: string })}
          <button type="button" aria-label={t("Common.close")} onClick={clearToast}>
            <Icon name="close" />
          </button>
        </Message>
      )}
    </div>
  );
}
