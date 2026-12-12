import { createApiHandler } from "@/features/ai-studio/http";
import { InputError, isObject } from "@/features/ai-studio/input";
import { asStudioArtist, studioArtist, studioTrends } from "@/lib/lab-catalog";
import { platformSessionFromRequest } from "@/lib/require-session";

const post = createApiHandler({
  async prepareInput(body, uid) {
    if (!isObject(body)) throw new InputError("Send an artist and campaign brief.");
    const [artist, trends] = await Promise.all([studioArtist(uid, body.artist_ref), studioTrends()]);
    if (!artist?.genre) throw new InputError("Choose an artist with a genre from a VYBE catalog.");
    return {
      artist: asStudioArtist(artist), trends, synthetic: artist.synthetic,
      campaign: body.campaign, constraints: body.constraints, platforms: body.platforms,
      selected_concept: body.selected_concept, strategy: body.strategy, section: body.section,
      instructions: body.instructions,
    };
  },
});

export async function POST(request, { params }) {
  const session = await platformSessionFromRequest(request);
  if (!session) return error(401, "Sign in to use AI Studio.");
  if (request.headers.get("origin") !== request.nextUrl.origin) return error(403, "Open AI Studio inside VYBE.");
  const { action } = await params;
  return post(request, action, session.uid);
}

function error(status, message) {
  return Response.json({ success: false, error: { message } }, { status, headers: { "Cache-Control": "no-store" } });
}
