/** @typedef {string | number | boolean | null | undefined} QueryValue */
/** @typedef {Record<string, QueryValue | QueryValue[]>} Query */
/** @typedef {{base?: string, signal?: AbortSignal, forecast?: boolean, timeoutMs?: number}} RequestOptions */
/** @typedef {{status: "error" | "unavailable", code?: number, reason: string, retryAfter?: string | null}} ApiFailure */
/** @template T @typedef {{status: "ready", data: T} | ApiFailure} ApiResult */
/** @template T @typedef {{ items: T[], total?: number, matching_count?: number, limit: number, as_of?: string, provenance?: {dataset_id?: string, revision?: string} }} Page */

export const DEFAULT_INTELLIGENCE_URL = "http://127.0.0.1:8000/api/v1/intelligence";
/** @param {unknown} id */
export const syntheticId = (id) => typeof id === "string" && /^vybe-\d{3}$/.test(id);
/** @param {unknown} id */
export const realId = (id) => typeof id === "string" && /^vybe-real-(?:(?:mb-)?[\da-f]{32}|wd-Q[1-9]\d{0,15})$/.test(id);
/** @param {string} id */
export const artistPath = (id, section = "", real = false) =>
  `${real ? "/real" : ""}/artists/${encodeURIComponent(id)}${section ? `/${section}` : ""}`;

/** @param {string} path @param {Query | undefined} query @param {string} [configuredBase] */
export function intelligenceUrl(path, query, configuredBase) {
  const base = (configuredBase?.trim() || DEFAULT_INTELLIGENCE_URL).replace(/\/+$/, "");
  const url = new URL(base);
  if (!["http:", "https:"].includes(url.protocol) || url.username || url.password || url.search || url.hash) {
    throw new Error("Invalid Intelligence API base URL.");
  }
  const request = new URL(base + path);
  for (const [key, values] of Object.entries(query ?? {})) {
    for (const value of Array.isArray(values) ? values : [values]) {
      if (value !== null && value !== undefined && value !== "") request.searchParams.append(key, String(value));
    }
  }
  return request;
}

/** @param {string | null} value */
export function retryDelay(value, now = Date.now()) {
  if (!value) return null;
  const delay = /^\d+$/.test(value) ? Number(value) * 1000 : Date.parse(value) - now;
  return Number.isFinite(delay) && delay <= 3000 ? Math.max(0, delay) : null;
}

/** @param {number} delay @param {AbortSignal} signal @returns {Promise<void>} */
function wait(delay, signal) {
  return new Promise((resolve, reject) => {
    signal.throwIfAborted();
    const timer = setTimeout(() => {
      signal.removeEventListener("abort", cancel);
      resolve();
    }, delay);
    function cancel() {
      clearTimeout(timer);
      reject(signal.reason);
    }
    signal.addEventListener("abort", cancel, { once: true });
  });
}

/** @template [T=unknown] @param {string} path @param {Query | undefined} query @param {RequestOptions} options @returns {Promise<ApiResult<T>>} */
export async function requestIntelligence(path, query, { base, signal, forecast = false, timeoutMs = 15000 } = {}) {
  const timeout = AbortSignal.timeout(forecast ? 30000 : timeoutMs);
  const requestSignal = signal ? AbortSignal.any([signal, timeout]) : timeout;
  let url;
  try { url = intelligenceUrl(path, query, base); }
  catch { return { status: "error", code: 503, reason: "Configure a valid Intelligence API URL." }; }

  try {
    /** @type {RequestInit} */
    const options = { signal: requestSignal, cache: "no-store", redirect: "error" };
    requestSignal.throwIfAborted();
    let response = await fetch(url, options);
    if (forecast && response.status === 503) {
      const header = response.headers.get("Retry-After");
      const delay = header ? retryDelay(header) : 1000;
      if (delay !== null) {
        await response.body?.cancel();
        await wait(delay, requestSignal);
        response = await fetch(url, options);
      }
    }
    const data = await response.json().catch(() => null);
    requestSignal.throwIfAborted();
    if (response.ok && data) return { status: "ready", data };
    const detail = typeof data?.detail === "string" ? data.detail
      : Array.isArray(data?.detail) ? data.detail.map((/** @type {{msg?: string}} */ entry) => entry?.msg).filter(Boolean).join(" ") : null;
    /** @type {Record<number, string>} */
    const reasons = {
      400: "The service rejected these analysis parameters.",
      401: "Intelligence API authorization is required.",
      403: "Intelligence API access was denied.",
      404: "The requested record is unavailable.",
      422: "Check the selected analysis parameters.",
      429: "The provider is rate limiting requests. Try again shortly.",
      503: "Intelligence is temporarily unavailable. Try again shortly.",
    };
    return {
      status: [404, 501].includes(response.status) ? "unavailable" : "error",
      code: response.ok ? 502 : response.status,
      reason: detail || reasons[response.status] || "Intelligence returned an unexpected response.",
      retryAfter: response.headers.get("Retry-After"),
    };
  } catch (error) {
    if (signal?.aborted) throw error;
    return {
      status: "error",
      code: timeout.aborted ? 504 : 503,
      reason: timeout.aborted ? "Intelligence took too long to respond." : "Could not reach the Intelligence API.",
    };
  }
}

/**
 * @template {Page<unknown>} T
 * @param {(path: string, query: Query) => Promise<ApiResult<T>>} request
 * @param {string} path
 * @param {Query} query
 * @param {number} limit
 * @returns {Promise<ApiResult<T>>}
 */
export async function readPages(request, path, query, limit) {
  const first = await request(path, { ...query, limit, offset: 0 });
  if (first.status !== "ready") return first;
  const { items, total = first.data.matching_count, limit: stride, provenance } = first.data;
  if (!Array.isArray(items) || typeof total !== "number" || !Number.isInteger(total) || total < 0
    || !Number.isInteger(stride) || stride < 1) {
    return { status: "error", reason: "Intelligence returned invalid pagination." };
  }
  if (total <= items.length) return first;
  const pages = await Promise.all(Array.from({ length: Math.ceil(total / stride) - 1 }, (_, index) =>
    request(path, { ...query, limit: stride, offset: (index + 1) * stride })));
  const allItems = [...items];
  for (const result of pages) {
    if (result.status !== "ready") return result;
    const { data } = result;
    if (!Array.isArray(data.items) || (data.total ?? data.matching_count) !== total
      || data.as_of !== first.data.as_of || data.provenance?.dataset_id !== provenance?.dataset_id
      || data.provenance?.revision !== provenance?.revision) {
      return { status: "error", reason: "The dataset changed. Reload to try again." };
    }
    allItems.push(...data.items);
  }
  return { ...first, data: { ...first.data, items: allItems } };
}

/** @template T @param {import("./contracts/intelligence").AnalyticalSection<T> | null | undefined} section */
export function readSection(section) {
  return section?.status === "available" ? section.data : null;
}
