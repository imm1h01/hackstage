import { createApiHandler } from "@/features/ai-studio/http";
import { InputError, isObject } from "@/features/ai-studio/input";
import { asStudioArtist, studioArtist, studioTrends } from "@/lib/lab-catalog";
import { studioEvidence } from "@/lib/intelligence-handoff";
import { platformSessionFromRequest } from "@/lib/require-session";
import { isAppOrigin } from "@/lib/request-origin";

const post = createApiHandler({
  async prepareInput(body, uid, signal) {
    if (!isObject(body)) throw new InputError("Send an artist and campaign brief.");
    const artist = await studioArtist(uid, body.artist_ref, { signal });
    const real = artist?.dataMode === "real_public_interest" || artist?.dataMode === "real_metadata";
    if (!artist || (!artist.genre && !real)) {
      throw new InputError("Artist evidence is unavailable. Reopen the profile and try again.");
    }
    const trends = real ? [] : await studioTrends(artist.asOf, signal);
    return {
      artist: asStudioArtist(artist), trends, synthetic: artist.synthetic,
      source_evidence: studioEvidence(artist),
      campaign: body.campaign, constraints: body.constraints, platforms: body.platforms,
      selected_concept: body.selected_concept, strategy: body.strategy, section: body.section,
      instructions: body.instructions,
    };
  },
});

export async function POST(request, { params }) {
  const session = await platformSessionFromRequest(request);
  if (!session) return error(401, "Sign in to use AI Studio.");
  if (!isAppOrigin(request)) return error(403, "Open AI Studio inside VYBE.");
  const { action } = await params;
  return post(request, action, session.uid);
}

function error(status, message) {
  return Response.json({ success: false, error: { message } }, { status, headers: { "Cache-Control": "no-store" } });
}
