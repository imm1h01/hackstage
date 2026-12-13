import { COLLECTION } from "./config.js";

export class SourceError extends Error {
  /** @param {string} code @param {string} message @param {{status?: number, retryable?: boolean, retryAfterMs?: number | null}} [details] */
  constructor(code, message, { status, retryable = false, retryAfterMs = null } = {}) {
    super(message);
    this.name = "SourceError";
    this.code = code;
    this.status = status ?? null;
    this.retryable = retryable;
    this.retryAfterMs = retryAfterMs;
  }
}

export function retryAfterMs(value, now = Date.now(), maximum = COLLECTION.maxRetryAfterMs) {
  if (!value) return null;
  const delay = /^\d+$/.test(value.trim()) ? Number(value) * 1000 : Date.parse(value) - now;
  return Number.isFinite(delay) && delay >= 0 && delay <= maximum ? delay : null;
}

function wait(delay, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) return reject(signal.reason);
    const timer = setTimeout(() => {
      signal?.removeEventListener("abort", cancel);
      resolve();
    }, delay);
    function cancel() {
      clearTimeout(timer);
      reject(signal.reason);
    }
    signal?.addEventListener("abort", cancel, { once: true });
  });
}

const statusErrors = {
  400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found", 429: "rate_limited",
};

async function attempt(url, { headers, timeoutMs, signal, fetchImpl }) {
  const timeout = AbortSignal.timeout(timeoutMs);
  const requestSignal = signal ? AbortSignal.any([signal, timeout]) : timeout;
  let response;
  try {
    response = await fetchImpl(url, { headers: { Accept: "application/json", ...headers }, signal: requestSignal, redirect: "follow", cache: "no-store" });
  } catch (error) {
    if (signal?.aborted) throw error;
    throw new SourceError(timeout.aborted ? "timeout" : "network_error",
      timeout.aborted ? `No response within ${timeoutMs} ms.` : "The source could not be reached.", { retryable: true });
  }
  const text = await response.text().catch(() => "");
  let body = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (!response.ok) {
    const retryable = response.status === 429 || response.status >= 500;
    throw Object.assign(new SourceError(statusErrors[response.status] ?? (response.status >= 500 ? "upstream_error" : "http_error"),
      `The source answered HTTP ${response.status}.`, {
        status: response.status, retryable, retryAfterMs: retryAfterMs(response.headers.get("retry-after")),
      }), { body });
  }
  if (body === null || typeof body !== "object") {
    throw new SourceError("invalid_json", "The source returned a response that is not JSON.", { status: response.status, retryable: true });
  }
  return body;
}

/**
 * Fetch JSON with a per-attempt timeout, bounded exponential backoff and Retry-After support.
 * Errors that cannot improve on retry (4xx other than 429, invalid payloads) fail immediately.
 */
export async function fetchJson(url, {
  headers = {}, timeoutMs = COLLECTION.timeoutMs, attempts = COLLECTION.attempts, backoffMs = COLLECTION.backoffMs,
  signal, fetchImpl = globalThis.fetch, onAttempt, random = Math.random,
} = {}) {
  let lastError;
  for (let index = 1; index <= attempts; index += 1) {
    onAttempt?.(index);
    try {
      return { body: await attempt(url, { headers, timeoutMs, signal, fetchImpl }), attempts: index };
    } catch (error) {
      if (!(error instanceof SourceError)) throw error;
      error.attempts = index;
      lastError = error;
      if (!error.retryable || index === attempts) break;
      const exponential = backoffMs * 2 ** (index - 1);
      await wait(error.retryAfterMs ?? Math.round(exponential + random() * backoffMs), signal);
    }
  }
  throw lastError;
}
