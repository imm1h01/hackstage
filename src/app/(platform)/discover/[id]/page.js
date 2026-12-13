import { Suspense } from "react";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArtistProfile } from "@/components/intelligence";
import { ArtistMarketFit, marketHref } from "@/components/market-intelligence";
import { NicheProfile } from "@/components/niche-catalog";
import { SelectedArtist } from "@/components/artist-selection";
import styles from "@/components/artist-brief.module.css";
import { getArtistChartFit } from "@/lib/chart-fit";
import { intelligenceRequest, normalizeArtist } from "@/lib/intelligence-api";
import { realId } from "@/lib/intelligence-http";
import { getRealModule, asOfDate } from "@/lib/intelligence";
import { labelCountry } from "@/lib/label-country";
import { marketName } from "@/lib/market-preference";
import { chartScope } from "@/lib/music-charts/config";
import { requirePlatformSession } from "@/lib/require-session";
import Loading from "../../loading";

async function RealArtist({ id, query }) {
  const [result, nicheResult, market] = await Promise.all([
    getRealModule(id, ""),
    intelligenceRequest("/real/niche/artists/" + encodeURIComponent(id)),
    labelCountry(),
  ]);
  const record = nicheResult.data;
  const profile = result.data;
  const identity = profile?.artist ?? record?.artist;
  if (!identity) return <section className="panel">
    <h1>Artist profile</h1>
    <p>{result.code === 404 && nicheResult.code === 404 ? "This artist is no longer in the catalog." : "The artist data is temporarily unavailable."}</p>
    <Link className="text-link" href="/discover">Back to Discover</Link>
  </section>;

  const asOf = asOfDate(query.asOf);
  const scope = chartScope(query.scope, chartScope((market ?? identity.country)?.toLowerCase(), null));
  const historyAvailable = profile?.capabilities?.history?.status === "available" && profile.metrics?.streams?.descriptive;
  const artist = {
    ...normalizeArtist({ artist: identity }), country: marketName(identity.country), artistType: identity.artist_type,
    dataMode: historyAvailable ? "real_streaming" : "real_metadata", asOf,
  };
  const fit = record && scope ? await getArtistChartFit(scope, record) : null;
  const compare = "/compare?" + new URLSearchParams({ artist: id });
  const studio = marketHref("/studio", { artist: id, asOf });
  return <div className={styles.page}>
    <ArtistProfile artist={artist} actions={<>
      <Link className="primary-button" href={compare}>Compare artist</Link>
      {identity.match_status === "verified_identity" && <Link className="secondary-button" href={studio} prefetch={false}>Plan in AI Studio</Link>}
      {historyAvailable && <Link className="text-link" href={marketHref("/forecast", { artist: id, asOf })} prefetch={false}>View listening history</Link>}
    </>}>
      <SelectedArtist context={{ artistId: id, name: identity.name, dataMode: artist.dataMode,
        providerIds: identity.provider_ids, capabilities: profile?.capabilities, asOf }} />
      {record ? <NicheProfile record={record} /> : <section className="panel">
        <h2>At a glance</h2>
        <p className={styles.subtle}>{identity.disambiguation || "Catalog records are limited for this artist."}</p>
      </section>}
      {record && scope && <ArtistMarketFit result={fit} id={id} scope={scope} profile />}
      {record && !scope && <p className={styles.subtle}>A chart comparison is unavailable for this market.</p>}
      {!historyAvailable && <p className={styles.subtle}>Daily stream history is unavailable.</p>}
      {record && identity.match_status === "verified_identity" && <Link className="text-link" href={marketHref("/label", { artist: id })} prefetch={false}>
        Plan a scenario in Label Simulator
      </Link>}
    </ArtistProfile>
  </div>;
}

async function ProfileData({ params, searchParams }) {
  await requirePlatformSession();
  const [{ id }, query] = await Promise.all([params, searchParams]);
  if (!realId(id)) notFound();
  return <RealArtist id={id} query={query} />;
}

export default function ProfilePage({ params, searchParams }) {
  return <Suspense fallback={<Loading />}><ProfileData params={params} searchParams={searchParams} /></Suspense>;
}
