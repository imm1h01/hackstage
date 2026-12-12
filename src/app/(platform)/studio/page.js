import { Suspense } from "react";
import { ToolHeader } from "@/components/intelligence-tools";
import AIStudio from "@/components/ai-studio";
import { artistId, sharedLabCatalog } from "@/lib/lab-catalog";
import { asOfDate, getRealProfile } from "@/lib/intelligence";
import { realId } from "@/lib/intelligence-http";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

export const instant = false;

async function CampaignBrief({ searchParams }) {
  const [session, query] = await Promise.all([requirePlatformSession(), searchParams]);
  const initialId = artistId(query.artist);
  const asOf = asOfDate(query.asOf);
  const artists = (await sharedLabCatalog(session.uid)).map(({ id, name, genre, source, synthetic, breakout_score }) =>
    ({ id, name, genre, source, synthetic, breakout_score }));
  const real = realId(initialId) ? await getRealProfile(initialId) : null;
  if (real) {
    artists.unshift({ id: initialId, name: real.artist.name, genre: real.artist.genre, source: "real",
      dataMode: real.capabilities.public_interest_views?.status === "available" ? "real_public_interest" : "real_metadata",
      providerIds: real.artist.provider_ids, capabilities: real.capabilities });
  }
  return <AIStudio key={`${initialId}:${asOf}`} artists={artists} initialId={initialId} asOf={asOf} uid={session.uid} />;
}

export default function StudioPage({ searchParams }) {
  return <>
    <ToolHeader title="AI Studio" label="THE LAB" description="Turn artist signals into a release strategy, then review it in the simulator." />
    <Suspense fallback={<Loading />}><CampaignBrief searchParams={searchParams} /></Suspense>
  </>;
}
