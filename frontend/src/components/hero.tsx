import type { ReactNode } from "react";

const WINDOWS = [
  ...[0, 1, 2, 3].map((n) => 232 + n * 23),
  ...[0, 1, 2, 3].map((n) => 404 + n * 23),
].flatMap((x) => [148, 180].map((y) => ({ x, y })));
const TREES = [
  { x: 60, size: 0.6 },
  { x: 150, size: 0.85 },
  { x: 515, size: 0.8 },
  { x: 585, size: 1.25 },
];

/** The band that opens a first page: a school under the mountains of Naryn. */
export function Hero({ children }: { children: ReactNode }) {
  return (
    <section className="hero">
      <div>{children}</div>
      <svg viewBox="0 0 640 240" preserveAspectRatio="xMaxYMax slice" aria-hidden="true">
        <g fill="#fff" opacity=".85">
          <path d="M60 62a14 14 0 0 1 26-7 17 17 0 0 1 31 3 11 11 0 0 1 9 15H52a9 9 0 0 1 8-11z" />
          <path d="M560 40a11 11 0 0 1 21-5 13 13 0 0 1 24 3 9 9 0 0 1 6 12h-58a7 7 0 0 1 7-10z" />
        </g>
        <path fill="#c3daf6" d="m0 210 96-88 52 36 92-100 84 84 74-68 92 74 66-50 84 72v40H0z" />
        <path
          fill="#fff"
          d="m240 58-33 36 16-3 14 8 15-9 19 0zM398 74l-26 24 14-1 11 7 13-7 13-3z"
        />
        <path fill="#a9cbee" d="m0 214 120-54 118 42 150-58 116 52 136-46v64H0z" />
        <path fill="#8cc06a" d="M0 212c150-14 470-14 640 0v28H0z" />
        <path fill="#6fa84f" d="M0 226c180-8 420-8 640 0v14H0z" />
        {TREES.map(({ x, size }) => (
          <g key={x} transform={`translate(${x} 218) scale(${size})`}>
            <path fill="#8a5a3a" d="M-3-30h6V0h-6z" />
            <path
              fill="#4f9a5b"
              d="M0-92c18 14 26 34 22 50-3 12-12 18-22 18s-19-6-22-18c-4-16 4-36 22-50z"
            />
            <path fill="#3d8450" d="M0-92c18 14 26 34 22 50-3 12-12 18-22 18z" />
          </g>
        ))}
        <path fill="#f3c877" d="M224 136h104v82H224zM394 136h104v82H394z" />
        <path fill="#40597e" d="M218 136l10-14h100v14zM394 122h100l10 14H394z" />
        <path fill="#f9d892" d="M322 104h78v114h-78z" />
        <path fill="#40597e" d="m361 66 50 36-5 7-45-32-45 32-5-7z" />
        <path fill="#f9d892" d="m361 77 39 28h-78z" />
        <circle cx="361" cy="108" r="13" fill="#fff" stroke="#40597e" strokeWidth="3" />
        <path
          fill="none"
          stroke="#40597e"
          strokeWidth="2.5"
          strokeLinecap="round"
          d="M361 100v8h6"
        />
        <path fill="#d9a552" d="M224 212h274v6H224z" />
        <g fill="#6fa9e6" stroke="#fff" strokeWidth="2">
          {WINDOWS.map(({ x, y }) => (
            <path key={`${x}-${y}`} d={`M${x} ${y}h15v20h-15zM${x + 7.5} ${y}v20`} />
          ))}
          <path d="M331 134h14v20h-14zM354 134h14v20h-14zM377 134h14v20h-14z" />
        </g>
        <path fill="#2f4d7c" d="M346 172h30v46h-30z" />
        <path stroke="#9cc4ff" strokeWidth="2" d="M361 172v46" />
        <path fill="#c9ced8" d="M334 214h54v5h-54z" />
        <path stroke="#6b7a90" strokeWidth="4" strokeLinecap="round" d="M452 218V54" />
        <path fill="#e0252f" d="M454 56c16-6 30 6 50 0v32c-20 6-34-6-50 0z" />
        <circle cx="479" cy="73" r="7" fill="#ffd93b" />
        <circle cx="479" cy="73" r="3.5" fill="none" stroke="#e0252f" />
      </svg>
    </section>
  );
}
