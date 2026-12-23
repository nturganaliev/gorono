"use client";

import { useParams } from "next/navigation";
import { LoadState } from "@/components/load-state";
import { SurveyEditor } from "@/components/survey/survey-editor";
import type { Survey } from "@/lib/survey";
import { useApi } from "@/lib/use-api";

export default function SurveyPage() {
  const { id } = useParams<{ id: string }>();
  const survey = useApi<Survey>(`/admin/surveys/${id}`);
  if (!survey.data) return <LoadState error={survey.error} reload={survey.reload} />;
  // A new revision from the server restarts the editor with that content.
  return (
    <SurveyEditor
      key={`${id}-${survey.data.revision}`}
      initial={survey.data}
      reload={survey.reload}
    />
  );
}
