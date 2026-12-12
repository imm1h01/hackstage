import { Suspense } from "react";
import { Dashboard } from "@/components/intelligence";
import { demoMode, getOverview } from "@/lib/intelligence";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

async function DashboardData() {
  await requirePlatformSession();
  return <Dashboard {...await getOverview()} demo={demoMode} />;
}

export default function DashboardPage() {
  return <Suspense fallback={<Loading />}><DashboardData /></Suspense>;
}
