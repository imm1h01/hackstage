import { Suspense } from "react";
import Recruitment from "@/components/recruitment";
import { ToolHeader } from "@/components/intelligence-tools";
import { artistId, asStudioArtist, sharedLabCatalog } from "@/lib/lab-catalog";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

export const metadata = { title: "Recruitment · VYBE" };
export const instant = false;

async function RecruitmentContent({ searchParams }) {
  const [session, query] = await Promise.all([requirePlatformSession(), searchParams]);
  const initialId = artistId(query.artist);
  const artists = (await sharedLabCatalog(session.uid)).map((artist) => {
    const { id, name, genre, country, breakout_score, metrics } = asStudioArtist(artist);
    return { id, name, genre, country, breakout_score, metrics, source: artist.source, synthetic: artist.synthetic };
  });
  return <Recruitment key={`${session.uid}:${initialId}`} artists={artists} initialId={initialId} uid={session.uid} />;
}

export default function RecruitmentPage({ searchParams }) {
  return <>
    <ToolHeader title="Recruitment" label="THE LAB" description="Find artists for your roster, compare their signals and track your outreach." />
    <Suspense fallback={<Loading />}><RecruitmentContent searchParams={searchParams} /></Suspense>
  </>;
}
