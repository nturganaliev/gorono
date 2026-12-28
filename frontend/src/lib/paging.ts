"use client";

import { useState, useSyncExternalStore } from "react";

export const PAGE_SIZES = [10, 20, 50, 100];
const DEFAULT = 20;
const KEY = "page-size";

/** One choice for every list, kept in this browser. */
let chosen: number | undefined;
const listeners = new Set<() => void>();

function read() {
  if (chosen === undefined) {
    let saved = 0;
    try {
      saved = Number(localStorage.getItem(KEY));
    } catch {
      // Storage can be switched off; the choice then lasts until the page is closed.
    }
    chosen = PAGE_SIZES.includes(saved) ? saved : DEFAULT;
  }
  return chosen;
}

function setSize(size: number) {
  chosen = size;
  try {
    localStorage.setItem(KEY, String(size));
  } catch {
    // See above.
  }
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}

/** Which page of a list to load. */
export function usePage() {
  const [page, setPage] = useState(1);
  const size = useSyncExternalStore(subscribe, read, () => DEFAULT);
  return {
    page,
    size,
    go: setPage,
    resize: (value: number) => {
      setPage(1);
      setSize(value);
    },
  };
}

/** The same for a list that has arrived whole. */
export function usePaged<T>(rows: T[]) {
  const pages = usePage();
  const page = Math.min(pages.page, lastPage(rows.length, pages.size));
  const start = (page - 1) * pages.size;
  return {
    rows: rows.slice(start, start + pages.size),
    pager: { ...pages, page, total: rows.length },
  };
}

export const lastPage = (total: number, size: number) => Math.max(1, Math.ceil(total / size));

/** The first, the last and the neighbours of the current page; null stands for a gap. */
export function pageNumbers(page: number, last: number): (number | null)[] {
  const shown = [1, page - 1, page, page + 1, last].filter((n) => n >= 1 && n <= last);
  return [...new Set(shown)].flatMap((n, index, all) => {
    const gap = n - (all[index - 1] ?? 0);
    // A gap of one page is that page.
    return gap === 2 ? [n - 1, n] : gap > 2 ? [null, n] : [n];
  });
}
