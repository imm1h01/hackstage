import { createApiHandler } from "@/features/ai-studio/http";
import { InputError, isObject } from "@/features/ai-studio/input";
import { asStudioArtist, studioArtist, studioTrends, withArtistGenre } from "@/lib/lab-catalog";
import { studioEvidence } from "@/lib/intelligence-handoff";
import { preferredMarket } from "@/lib/market-preference";
import { platformSessionFromRequest } from "@/lib/require-session";
import { isAppOrigin } from "@/lib/request-origin";

const post = createApiHandler({
  async prepareInput(body, uid, signal) {
    if (!isObject(body)) throw new InputError("Send an artist and campaign brief.");
    const [artist, { trends, marketEvidence }] = await Promise.all([
      studioArtist(body.artist_ref, { signal }),
      studioTrends(preferredMarket(body.campaign?.target_market), signal),
    ]);
    if (!artist) {
      throw new InputError("Artist evidence is unavailable. Reopen the profile and try again.");
    }
    const studio = asStudioArtist(artist);
    return {
      artist: studio, trends: withArtistGenre(trends, studio.genre),
      source_evidence: { ...studioEvidence(artist), marketEvidence },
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
