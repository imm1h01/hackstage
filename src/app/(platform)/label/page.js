import { Suspense } from "react";
import LabelSimulator from "@/components/label-simulator";
import { artistId } from "@/lib/lab-catalog";
import { asOfDate } from "@/lib/intelligence";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../loading";

export const metadata = { title: "Label Simulator · VYBE" };
// The workspace and simulator API both require a request-time session.
export const instant = false;

async function LabelContent({ searchParams }) {
  const [session, query] = await Promise.all([requirePlatformSession(), searchParams]);
  const id = artistId(query.artist);
  const asOf = asOfDate(query.asOf);
  return <LabelSimulator key={`${id}:${query.from}:${asOf}`} preferredArtist={id} asOf={asOf} fromStudio={query.from === "studio"} uid={session.uid} />;
}

export default function LabelPage({ searchParams }) {
  return <Suspense fallback={<Loading />}><LabelContent searchParams={searchParams} /></Suspense>;
}
