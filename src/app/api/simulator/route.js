import { platformSessionFromRequest } from "@/lib/require-session";
import { SimulatorError, simulatorRequest } from "@/lib/label-simulator";
import { artistId, asSimulationArtist, studioArtist } from "@/lib/lab-catalog";
import { readJson } from "@/lib/lab-http";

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
    if (id && !artists.some((artist) => artist.id === id)) {
      const signed = label.signed_artists.find((artist) => artist.id === id);
      const artist = signed ?? asSimulationArtist(await studioArtist(session.uid, { id, source: "discover" }).catch(() => null));
      if (artist) artists.unshift({ ...artist, source: "discover" });
      else artistNotice = "This artist needs a listener baseline, a breakout score, and all six normalized metrics before signing.";
    }
    return reply({ label, artists, artistNotice });
  } catch (error) {
    return failure(error);
  }
}

export async function POST(request) {
  const session = await platformSessionFromRequest(request);
  if (!session) return reply({ error: "Sign in to use the simulator." }, 401);
  if (request.headers.get("origin") !== request.nextUrl.origin) return reply({ error: "This request must come from VYBE." }, 403);
  let operation;
  try { operation = await readJson(request); }
  catch { return reply({ error: "Invalid simulator request." }, 400); }
  const path = operations.get(operation?.action);
  const body = operation?.payload ?? {};
  if (!path || typeof body !== "object" || Array.isArray(body)) return reply({ error: "Invalid simulator operation." }, 400);
  try {
    if (operation.action === "sign" && body.source === "discover") {
      const id = artistId(body.artist_id);
      const artist = asSimulationArtist(id && await studioArtist(session.uid, { id, source: "discover" }));
      if (!artist) return reply({ error: "This profile is missing required simulator inputs." }, 422);
      return reply(await simulatorRequest(session.uid, "/api/label/sign-intelligence", artist));
    }
    return reply(await simulatorRequest(session.uid, path, body));
  } catch (error) {
    return failure(error);
  }
}
