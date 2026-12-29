"use client";

import { useTranslations } from "next-intl";
import { useAuth } from "@/components/auth-provider";
import { LoadState } from "@/components/load-state";
import { SchoolMapSection } from "@/components/school-map-section";
import type { Overview } from "@/lib/progress";
import type { School } from "@/lib/types";
import { useApi } from "@/lib/use-api";

/** For everyone, like the map on the main page; those who signed in find their school marked. */
export default function MapPage() {
  const t = useTranslations();
  const { user } = useAuth();
  if (user === undefined) return <p role="status">{t("App.loading")}</p>;
  if (user?.status === "ACTIVE" && user.membership?.role === "GORONO_ADMIN") return <AdminMap />;
  return <SchoolMapSection heading="h1" own={user?.membership?.school} />;
}

function AdminMap() {
  const overview = useApi<Overview>("/admin/overview");
  const schools = useApi<School[]>("/admin/schools");
  if (!overview.data || !schools.data) {
    return (
      <LoadState
        error={overview.error ?? schools.error}
        reload={() => {
          overview.reload();
          schools.reload();
        }}
      />
    );
  }
  return (
    <SchoolMapSection
      heading="h1"
      progress={overview.data.schools}
      schoolsWithStaff={schools.data}
    />
  );
}
