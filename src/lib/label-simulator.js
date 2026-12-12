import "server-only";

import { createHash } from "node:crypto";

export class SimulatorError extends Error {
  constructor(message, status = 503) {
    super(message);
    this.status = status;
  }
}

export async function simulatorRequest(uid, path, body) {
  const base = (process.env.LABEL_SIMULATOR_API_URL || "http://127.0.0.1:8001").replace(/\/+$/, "");
  const token = process.env.LABEL_SIMULATOR_TOKEN?.trim();
  if (!token) throw new SimulatorError("The Label Simulator service is not configured.");
  const player = createHash("sha256").update(uid).digest("hex");

  let response;
  try {
    response = await fetch(`${base}${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers: { "Content-Type": "application/json", "X-Vybe-Gateway": token, "X-Vybe-Player": player },
      body: body === undefined ? undefined : JSON.stringify(body),
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(8000),
    });
  } catch {
    throw new SimulatorError("Label Simulator is offline. Start the service and try again.");
  }

  const data = await response.json().catch(() => null);
  if (response.ok && data) return data;
  if (response.status === 400 || response.status === 409 || response.status === 422) {
    const detail = typeof data?.detail === "string" ? data.detail
      : data?.detail?.[0]?.msg ?? "Check the selected artist and campaign values.";
    throw new SimulatorError(detail, response.status);
  }
  throw new SimulatorError("The simulator could not load or save this game.");
}
