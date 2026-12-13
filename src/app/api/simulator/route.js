import { platformSessionFromRequest } from "@/lib/require-session";
import { SimulatorError, simulatorRequest } from "@/lib/label-simulator";
import { artistId, sharedLabCatalog } from "@/lib/lab-catalog";
import { hypotheticalSimulationArtist } from "@/lib/intelligence-handoff";
import { getRealProfile } from "@/lib/intelligence";
import { realId } from "@/lib/intelligence-http";
import { readJson } from "@/lib/lab-http";
import { isAppOrigin } from "@/lib/request-origin";
import { labelCountryFromRequest } from "@/lib/label-country";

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
    const id = artistId(request.nextUrl.searchParams.get("artist"));
    const [label, artists, profile] = await Promise.all([
      simulatorRequest(session.uid, "/api/label"),
      sharedLabCatalog(24, labelCountryFromRequest(request)).catch(() => []),
      realId(id) ? getRealProfile(id).catch(() => null) : null,
    ]);
    if (!Array.isArray(label.signed_artists)) throw new SimulatorError("The Label Simulator service returned an invalid game response.");
    const signed = label.signed_artists.find((artist) => artist.id === `scenario-${id}`);
    const hypothetical = profile?.artist.match_status === "verified_identity" ? { id, name: profile.artist.name } : null;
    return reply({
      label, artists, hypothetical, signedHypotheticalId: signed?.id,
      artistNotice: id && !hypothetical && !signed ? "This artist could not be verified. Choose an artist from Discover." : "",
    });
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
    if (operation.action === "sign") {
      if (body.source !== "hypothetical") return reply({ error: "Select a verified artist and enter the scenario inputs." }, 422);
      const id = artistId(body.artist_id);
      const profile = realId(id) && await getRealProfile(id);
      const artist = profile?.artist.match_status === "verified_identity" && hypotheticalSimulationArtist(profile.artist, body);
      if (!artist) return reply({ error: "Confirm the hypothetical scenario and provide whole-number inputs." }, 422);
      const result = await simulatorRequest(session.uid, "/api/label/sign-intelligence", artist);
      return reply({ ...result, scenarioArtistId: artist.id });
    }
    return reply(await simulatorRequest(session.uid, path, body));
  } catch (error) {
    return failure(error);
  }
}
