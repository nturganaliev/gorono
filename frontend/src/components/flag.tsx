import type { Language } from "@/lib/survey";

const RAYS = Array.from({ length: 20 }, (_, index) => index * 18);

/** Drawn, because Windows shows flag emoji as two letters. The link around it names the language. */
export function Flag({ language }: { language: Language }) {
  return (
    <svg className="flag" viewBox="0 0 30 20" aria-hidden="true">
      {language === "ru" ? (
        <>
          <path fill="#fff" d="M0 0h30v7H0z" />
          <path fill="#0039a6" d="M0 6.67h30v7H0z" />
          <path fill="#d52b1e" d="M0 13.33h30V20H0z" />
        </>
      ) : (
        <>
          <path fill="#d8202c" d="M0 0h30v20H0z" />
          {RAYS.map((angle) => (
            <path
              key={angle}
              fill="#ffe600"
              d="m15 3.4.8 3h-1.6z"
              transform={`rotate(${angle} 15 10)`}
            />
          ))}
          <circle cx="15" cy="10" r="4" fill="#ffe600" />
          <circle cx="15" cy="10" r="2.3" fill="none" stroke="#d8202c" strokeWidth=".6" />
          <path stroke="#d8202c" strokeWidth=".5" d="m13.4 8.4 3.2 3.2m0-3.2-3.2 3.2" />
        </>
      )}
    </svg>
  );
}
