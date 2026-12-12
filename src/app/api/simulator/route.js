import { platformSessionFromRequest } from "@/lib/require-session";
import { SimulatorError, simulatorRequest } from "@/lib/label-simulator";
import { artistId, simulationSource } from "@/lib/lab-catalog";
import { asSimulationArtist, gameAssumptions, hypotheticalSimulationArtist } from "@/lib/intelligence-handoff";
import { getRealProfile } from "@/lib/intelligence";
import { realId } from "@/lib/intelligence-http";
import { readJson } from "@/lib/lab-http";
import { isAppOrigin } from "@/lib/request-origin";

const operations = new Map([
  ["sign", "/api/label/sign"],
  ["compare", "/api/campaigns/compare"],
  ["schedule", "/api/campaigns/schedule"],
  ["advance", "/api/game/advance"],
  ["reset", "/api/label/reset"],
]);

function reply(data, status = 200) {
  return Response.json(data, { status, headers: { "Cache-Control": "private, no-store" } });
}

function failure(error) {
  if (error instanceof SimulatorError) return reply({ error: error.message }, error.status);
  return reply({ error: "Unexpected simulator error." }, 500);
}

export async function GET(request) {
  const session = await platformSessionFromRequest(request);
  if (!session) return reply({ error: "Sign in to open the simulator." }, 401);
  try {
    const [label, artists] = await Promise.all([
      simulatorRequest(session.uid, "/api/label"), simulatorRequest(session.uid, "/api/artists"),
    ]);
    const id = artistId(request.nextUrl.searchParams.get("artist"));
    let artistNotice = "";
    if (realId(id)) {
      const signed = label.signed_artists.find((artist) => artist.id === `scenario-${id}`);
      const profile = signed ? null : await getRealProfile(id);
      return reply({ label, artists, hypothetical: profile ? { id, name: profile.artist.name } : null,
        signedHypotheticalId: signed?.id });
    }
    if (id && !artists.some((artist) => artist.id === id)) {
      const signed = label.signed_artists.find((artist) => artist.id === id);
      const source = signed ? null : await simulationSource(id, request.nextUrl.searchParams.get("asOf"));
      const artist = signed ?? asSimulationArtist(source);
      if (artist) {
        artists.unshift({ ...artist, source: "discover", asOf: source?.asOf, listenerDate: source?.listenerDate });
        artistNotice = gameAssumptions;
      } else {
        artistNotice = "An import requires a synthetic artist with daily listener observations, a Breakout score and supported Trend DNA scores.";
      }
    }
    return reply({ label, artists, artistNotice });
  } catch (error) {
    return failure(error);
  }
}

export async function POST(request) {
  const session = await platformSessionFromRequest(request);
  if (!session) return reply({ error: "Sign in to use the simulator." }, 401);
  if (!isAppOrigin(request)) return reply({ error: "This request must come from VYBE." }, 403);
  let operation;
  try { operation = await readJson(request); }
  catch { return reply({ error: "Invalid simulator request." }, 400); }
  const path = operations.get(operation?.action);
  const body = operation?.payload ?? {};
  if (!path || typeof body !== "object" || Array.isArray(body)) return reply({ error: "Invalid simulator operation." }, 400);
  try {
    if (operation.action === "sign" && body.source === "hypothetical") {
      const id = artistId(body.artist_id);
      const profile = realId(id) && await getRealProfile(id);
      const artist = hypotheticalSimulationArtist(profile?.artist, body);
      if (!artist) return reply({ error: "Confirm the hypothetical scenario and provide whole-number inputs." }, 422);
      const result = await simulatorRequest(session.uid, "/api/label/sign-intelligence", artist);
      return reply({ ...result, scenarioArtistId: artist.id });
    }
    if (operation.action === "sign" && body.source === "discover") {
      const id = artistId(body.artist_id);
      const artist = asSimulationArtist(id && await simulationSource(id, body.asOf));
      if (!artist) return reply({ error: "This profile is missing required simulator inputs." }, 422);
      return reply(await simulatorRequest(session.uid, "/api/label/sign-intelligence", artist));
    }
    return reply(await simulatorRequest(session.uid, path, body));
  } catch (error) {
    return failure(error);
  }
}
