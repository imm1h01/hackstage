import { Suspense } from "react";
import { ToolHeader } from "@/components/intelligence-tools";
import AIStudio from "@/components/ai-studio";
import { artistId, sharedLabCatalog } from "@/lib/lab-catalog";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

export const instant = false;

async function CampaignBrief({ searchParams }) {
  const [session, query] = await Promise.all([requirePlatformSession(), searchParams]);
  const initialId = artistId(query.artist);
  const artists = (await sharedLabCatalog(session.uid)).map(({ id, name, genre, source, synthetic, breakout_score }) =>
    ({ id, name, genre, source, synthetic, breakout_score }));
  return <AIStudio key={initialId} artists={artists} initialId={initialId} uid={session.uid} />;
}

export default function StudioPage({ searchParams }) {
  return <>
    <ToolHeader title="AI Studio" label="THE LAB" description="Turn artist signals into a release strategy, then review it in the simulator." />
    <Suspense fallback={<Loading />}><CampaignBrief searchParams={searchParams} /></Suspense>
  </>;
}
