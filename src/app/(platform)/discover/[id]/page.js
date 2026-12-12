import { Suspense } from "react";
import { notFound } from "next/navigation";
import { ArtistProfile } from "@/components/intelligence";
import { demoMode, getArtistIntelligence } from "@/lib/intelligence";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../../loading";

async function ProfileData({ params }) {
  await requirePlatformSession();
  const { id } = await params;
  const artist = await getArtistIntelligence(id);
  if (!artist) notFound();
  return <ArtistProfile artist={artist} demo={demoMode} />;
}

export default function ProfilePage({ params }) {
  return <Suspense fallback={<Loading />}><ProfileData params={params} /></Suspense>;
}
