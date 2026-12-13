import "server-only";

import { createHash } from "node:crypto";
import { connection } from "next/server";

export class SimulatorError extends Error {
  constructor(message, status = 503) {
    super(message);
    this.status = status;
  }
}

export async function simulatorRequest(uid, path, body) {
  await connection();
  const host = process.env.VYBE_LABEL_SIMULATOR_INTERNAL_URL?.trim() || process.env.LABEL_SIMULATOR_API_URL?.trim();
  const token = process.env.LABEL_SIMULATOR_TOKEN?.trim();
  // Name the missing setting: values are never shown, and env changes apply only to a new deployment.
  if (!token) throw new SimulatorError("Label Simulator: LABEL_SIMULATOR_TOKEN is not set for the app service in this environment. Add it in Vercel for app and label-simulator with the same value, then redeploy.");
  if (!host && process.env.VERCEL === "1") throw new SimulatorError("Label Simulator: the service address is missing. Vercel sets VYBE_LABEL_SIMULATOR_INTERNAL_URL when label-simulator is deployed as a service of this project; otherwise set LABEL_SIMULATOR_API_URL, then redeploy.");
  const base = (host || "http://127.0.0.1:8001").replace(/\/+$/, "");
  const player = createHash("sha256").update(uid).digest("hex");

  let response;
  try {
    response = await fetch(new URL(`${base}${path}`), {
      method: body === undefined ? "GET" : "POST",
      headers: { "Content-Type": "application/json", "X-Vybe-Gateway": token, "X-Vybe-Player": player },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(20000),
    });
  } catch {
    throw new SimulatorError(process.env.VERCEL === "1"
      ? "The Label Simulator service did not respond. Check the label-simulator runtime logs, then retry."
      : "Label Simulator is offline. Start the service and try again.");
  }

  const data = await response.json().catch(() => null);
  if (response.ok && data) return data;
  if (response.status === 401) throw new SimulatorError("The Label Simulator service rejected the gateway token. Verify that LABEL_SIMULATOR_TOKEN matches across both services.");
  if (response.status === 404 || (response.ok && !data)) {
    throw new SimulatorError("The Label Simulator API route was not served. Check that the app binding points to label-simulator.");
  }
  if (response.status === 503 && typeof data?.detail === "string") throw new SimulatorError(data.detail);
  if (response.status === 400 || response.status === 409 || response.status === 422) {
    const detail = typeof data?.detail === "string" ? data.detail
      : data?.detail?.[0]?.msg ?? "Check the selected artist and campaign values.";
    throw new SimulatorError(detail, response.status);
  }
  throw new SimulatorError("The simulator could not load or save this game.");
}
