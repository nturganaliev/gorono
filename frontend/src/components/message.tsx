"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { Icon, type IconName } from "./icon";

const ICONS = {
  bad: "problem",
  warn: "problem",
  ok: "answered",
  info: "info",
} as const satisfies Record<string, IconName>;

type Props = { tone: keyof typeof ICONS; children: ReactNode };

/** Something the person must not miss. What went wrong is also brought into view. */
export function Message({ tone, children }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (tone === "bad") ref.current?.scrollIntoView?.({ block: "nearest" });
  }, [tone]);
  const urgent = tone === "bad" || tone === "warn";
  return (
    <div ref={ref} role={urgent ? "alert" : "status"} className="message" data-tone={tone}>
      <Icon name={ICONS[tone]} />
      <div>{children}</div>
    </div>
  );
}
