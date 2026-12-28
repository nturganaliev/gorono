import type { ReactNode } from "react";

/** The coloured band that opens a first page, with the mountains around Naryn. */
export function Hero({ children }: { children: ReactNode }) {
  return (
    <section className="hero">
      <div>{children}</div>
      <svg viewBox="0 0 800 160" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
        <circle cx="640" cy="52" r="26" fill="#f2b63c" />
        <path fill="#2f86a3" d="M0 160V96l90-52 70 48 96-72 104 84 92-58 110 70 88-46 150 62v28z" />
        <path fill="#fff" d="m256 20-31 23 17 5 13-8 15 9 16-5zM90 44 66 58l13 4 12-7 14 6 7-2z" />
        <path fill="#1c6a87" d="M0 160v-26l120-46 130 52 140-60 150 58 120-44 140 44v22z" />
      </svg>
    </section>
  );
}
