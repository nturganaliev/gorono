"use client";

import dynamic from "next/dynamic";
import { useTranslations } from "next-intl";
import type { SchoolMapProps } from "./school-map";

// The drawing is loaded after the page, so it never keeps the page waiting.
const SchoolMap = dynamic(() => import("./school-map"), { ssr: false });

export function SchoolMapSection({
  heading: Heading = "h2",
  ...props
}: SchoolMapProps & { heading?: "h1" | "h2" }) {
  const t = useTranslations("Map");
  return (
    <section className="status">
      <Heading>{t("title")}</Heading>
      <p>{t("text")}</p>
      <SchoolMap {...props} />
    </section>
  );
}
