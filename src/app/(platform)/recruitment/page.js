import { Suspense } from "react";
import Recruitment from "@/components/recruitment";
import { ToolHeader } from "@/components/intelligence-tools";
import { artistId, sharedLabCatalog } from "@/lib/lab-catalog";
import { getRealProfile } from "@/lib/intelligence";
import { realId } from "@/lib/intelligence-http";
import { requirePlatformSession } from "@/lib/require-session";
import { labelCountry } from "@/lib/label-country";
import Loading from "../loading";

export const metadata = { title: "Recruitment · VYBE" };
export const instant = false;

async function RecruitmentContent({ searchParams }) {
  const [session, query] = await Promise.all([requirePlatformSession(), searchParams]);
  const initialId = artistId(query.artist);
  const [artists, profile] = await Promise.all([
    labelCountry().then((country) => sharedLabCatalog(null, country)), realId(initialId) ? getRealProfile(initialId) : null,
  ]);
  if (profile?.artist.match_status === "verified_identity" && !artists.some(({ id }) => id === initialId)) {
    const { name, genre, country } = profile.artist;
    artists.unshift({ id: initialId, name, genre, country });
  }
  return <Recruitment key={`${session.uid}:${initialId}`} artists={artists} initialId={initialId} uid={session.uid} />;
}

export default function RecruitmentPage({ searchParams }) {
  return <>
    <ToolHeader title="Recruitment" label="THE LAB" description="Find artists for your roster, compare their signals and track your outreach." />
    <Suspense fallback={<Loading />}><RecruitmentContent searchParams={searchParams} /></Suspense>
  </>;
}
