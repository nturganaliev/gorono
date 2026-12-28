"use client";

import { useTranslations } from "next-intl";
import { useId, useRef } from "react";
import { lastPage, PAGE_SIZES, pageNumbers } from "@/lib/paging";

type Props = {
  page: number;
  size: number;
  total: number;
  go: (page: number) => void;
  resize: (size: number) => void;
};

/** Stands right after its list. Nothing when even the smallest page holds the whole list. */
export function Pager({ page, size, total, go, resize }: Props) {
  const t = useTranslations("Pages");
  const id = useId();
  const ref = useRef<HTMLElement>(null);
  if (total <= PAGE_SIZES[0]!) return null;
  const last = lastPage(total, size);

  function open(number: number) {
    go(number);
    ref.current?.previousElementSibling?.scrollIntoView?.();
  }

  return (
    <nav className="pager" aria-label={t("pages")} ref={ref}>
      <span role="status">
        {t("shown", { from: (page - 1) * size + 1, to: Math.min(page * size, total), total })}
      </span>
      {last > 1 && (
        <div className="actions">
          <button
            type="button"
            className="secondary small"
            aria-label={t("previous")}
            disabled={page === 1}
            onClick={() => open(page - 1)}
          >
            ‹
          </button>
          {pageNumbers(page, last).map((number, index) =>
            number === null ? (
              <span key={`gap-${index}`}>…</span>
            ) : (
              <button
                key={number}
                type="button"
                className={number === page ? "small" : "secondary small"}
                aria-label={t("page", { number })}
                aria-current={number === page ? "page" : undefined}
                onClick={() => open(number)}
              >
                {number}
              </button>
            ),
          )}
          <button
            type="button"
            className="secondary small"
            aria-label={t("next")}
            disabled={page === last}
            onClick={() => open(page + 1)}
          >
            ›
          </button>
        </div>
      )}
      <label htmlFor={id}>
        {t("perPage")}
        <select
          id={id}
          value={size}
          onChange={(event) => resize(Number(event.currentTarget.value))}
        >
          {PAGE_SIZES.map((value) => (
            <option key={value}>{value}</option>
          ))}
        </select>
      </label>
    </nav>
  );
}
