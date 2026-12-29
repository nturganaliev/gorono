"use client";

import dynamic from "next/dynamic";
import { useTranslations } from "next-intl";
import type { SchoolMapProps } from "./school-map";

// The drawing is loaded after the page, so it never keeps the page waiting.
const SchoolMap = dynamic(() => import("./school-map"), { ssr: false });

export function SchoolMapSection(props: SchoolMapProps) {
  const t = useTranslations("Map");
  return (
    <section className="status">
      <h1>{t("title")}</h1>
      <p>{t("text")}</p>
      <SchoolMap {...props} />
    </section>
  );
}
