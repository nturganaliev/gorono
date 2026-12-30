import type { Metadata } from "next";
import { PublicSurvey } from "@/components/public/public-survey";

/** Whoever has the link may answer, but search engines must not hand it out. */
export const metadata: Metadata = { robots: { index: false, follow: false } };

export default async function PublicSurveyPage({ params }: PageProps<"/[locale]/s/[code]">) {
  const { code } = await params;
  return <PublicSurvey code={code} />;
}
