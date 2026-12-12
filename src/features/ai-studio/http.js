import { InputError } from './input.js';
import { createStudio } from './index.js';

const MAX_BYTES = 192 * 1024;
const WINDOW_MS = 60_000;
const JOINED_LIMIT = 40;
const GLOBAL_LIMIT = 120;

class HttpError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function parseRequest(request) {
  if (request.headers.get('content-type')?.split(';')[0].trim().toLowerCase() !== 'application/json') {
    throw new HttpError(415, 'UNSUPPORTED_MEDIA_TYPE', 'Send the request as application/json.');
  }
  const tooLarge = () => new HttpError(413, 'REQUEST_TOO_LARGE', 'Request body exceeds 192 KiB.');
  if (Number(request.headers.get('content-length')) > MAX_BYTES) throw tooLarge();
  if (!request.body) throw new InputError('A JSON request body is required.');
  const reader = request.body.getReader();
  const decoder = new TextDecoder('utf-8', { fatal: true });
  let bytes = 0;
  let json = '';
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      bytes += value.byteLength;
      if (bytes > MAX_BYTES) throw tooLarge();
      json += decoder.decode(value, { stream: true });
    }
    return JSON.parse(json + decoder.decode());
  } catch (error) {
    void reader.cancel().catch(() => {});
    if (error instanceof HttpError) throw error;
    throw new InputError('The request body must be valid JSON.');
  } finally {
    reader.releaseLock();
  }
}

function response(body, status = 200, headers = {}) {
  return Response.json(body, { status, headers: { 'Cache-Control': 'no-store', ...headers } });
}

/** Create a Next.js-compatible request handler with per-process abuse controls. */
export function createApiHandler({
  studio = createStudio(), now = Date.now, clientHeader = process.env.VYBE_TRUSTED_CLIENT_IP_HEADER,
  prepareInput = (body) => body,
} = {}) {
  const handlers = new Map([
    ['campaign', studio.generateCampaignStrategy], ['concepts', studio.generateCampaignConcepts],
    ['content', studio.generateContentIdeas], ['calendar', studio.generateReleaseCalendar],
    ['analysis', studio.analyze], ['artist', studio.analyzeArtistForCampaign], ['trends', studio.generateTrendInsights],
    ['audience', studio.generateAudiencePositioning], ['channels', studio.generateChannelRecommendations],
    ['evaluate', studio.evaluateCampaign], ['regenerate', studio.regenerateCampaignSection],
  ]);
  let windowStarted = now();
  let requests = 0;
  let inFlight = 0;
  const clients = new Map();

  return async function post(request, action, accountId) {
    const handler = handlers.get(action);
    if (!handler) return response({ success: false, error: { code: 'NOT_FOUND', message: 'Unknown AI Studio operation.' } }, 404);
    const time = now();
    if (time - windowStarted >= WINDOW_MS) {
      windowStarted = time;
      requests = 0;
      clients.clear();
    }
    const client = accountId ?? (clientHeader && request.headers.get(clientHeader)?.slice(0, 100) || 'shared');
    const count = clients.get(client) ?? 0;
    if (requests >= GLOBAL_LIMIT || count >= JOINED_LIMIT || inFlight >= 8) {
      const retryAfter = inFlight >= 8 ? 2 : Math.max(1, Math.ceil((windowStarted + WINDOW_MS - time) / 1000));
      return response({ success: false, error: { code: 'RATE_LIMITED', message: 'AI Studio is busy. Try again shortly.' } },
        429, { 'Retry-After': String(retryAfter) });
    }
    requests += 1;
    inFlight += 1;
    clients.set(client, count + 1);
    try {
      return response({ success: true, ...await handler(
        await prepareInput(await parseRequest(request), accountId, request.signal), request.signal,
      ) });
    } catch (error) {
      if (error instanceof InputError) {
        return response({ success: false, error: { code: 'INVALID_INPUT', message: error.message } }, 400);
      }
      if (error instanceof HttpError) {
        return response({ success: false, error: { code: error.code, message: error.message } }, error.status);
      }
      return response({ success: false, error: { code: 'INTERNAL_ERROR', message: 'AI Studio could not complete this request.' } }, 500);
    } finally {
      inFlight -= 1;
    }
  };
}
