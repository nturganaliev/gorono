"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

type Props = { label: string; button: ReactNode; className?: string; children: ReactNode };

/** A button with a small list under it. Escape, a choice or a click elsewhere closes the list. */
export function Menu({ label, button, className, children }: Props) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function leave(event: Event) {
      if (!ref.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", leave);
    document.addEventListener("focusin", leave);
    return () => {
      document.removeEventListener("pointerdown", leave);
      document.removeEventListener("focusin", leave);
    };
  }, [open]);

  return (
    <div
      className="drop"
      ref={ref}
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !open) return;
        setOpen(false);
        ref.current?.querySelector("button")?.focus();
      }}
    >
      <button
        type="button"
        className={className}
        aria-label={label}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {button}
      </button>
      {open && (
        <div className="drop-list" onClick={() => setOpen(false)}>
          {children}
        </div>
      )}
    </div>
  );
}
