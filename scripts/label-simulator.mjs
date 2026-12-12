import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { loadEnvFile } from "node:process";
import { fileURLToPath } from "node:url";

try {
  loadEnvFile(new URL("../.env.local", import.meta.url));
} catch (error) {
  if (error.code !== "ENOENT") throw error;
}

const host = "127.0.0.1";

function portIsFree(port) {
  return new Promise((resolve, reject) => {
    const probe = createServer();
    probe.once("error", (error) => {
      if (error.code === "EADDRINUSE") resolve(false);
      else reject(error);
    });
    probe.listen({ host, port, exclusive: true }, () => {
      probe.close((error) => error ? reject(error) : resolve(true));
    });
  });
}

async function isSimulatorRunning(origin) {
  try {
    const response = await fetch(origin, { redirect: "error", signal: AbortSignal.timeout(2000) });
    if (!response.ok) return false;
    const status = await response.json();
    return status?.service === "VYBE Label Simulator" && status.status === "online";
  } catch {
    return false;
  }
}

function startSimulator(port) {
  const cwd = fileURLToPath(new URL("../services/label-simulator/", import.meta.url));
  const child = spawn("uv", [
    "run", "--no-project", "--python", "3.13", "--with-requirements", "requirements.txt",
    "uvicorn", "app.main:app", "--host", host, "--port", String(port),
  ], { cwd, stdio: "inherit", windowsHide: true });

  child.on("error", (error) => {
    console.error(error.code === "ENOENT" ? "Install uv to run the Label Simulator service." : error.message);
    process.exitCode = 1;
  });
  child.on("exit", async (code) => {
    const origin = `http://${host}:${port}`;
    if (code && await isSimulatorRunning(origin)) {
      console.log(`VYBE Label Simulator is already running at ${origin}.`);
      process.exitCode = 0;
    } else {
      process.exitCode = code ?? 1;
    }
  });
  for (const signal of ["SIGINT", "SIGTERM"]) {
    process.once(signal, () => child.kill(signal));
  }
}

async function run() {
  const port = Number(process.env.LABEL_SIMULATOR_PORT || "8001");
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error("LABEL_SIMULATOR_PORT must be a port number from 1 to 65535.");
  if (!process.env.LABEL_SIMULATOR_TOKEN?.trim()) throw new Error("Set LABEL_SIMULATOR_TOKEN in .env.local before starting the simulator.");

  const origin = `http://${host}:${port}`;
  if (await portIsFree(port)) {
    startSimulator(port);
  } else if (await isSimulatorRunning(origin)) {
    console.log(`VYBE Label Simulator is already running at ${origin}.`);
  } else {
    throw new Error(`Port ${port} is in use by another service. Set LABEL_SIMULATOR_PORT and LABEL_SIMULATOR_API_URL to the same free port in .env.local.`);
  }
}

try {
  await run();
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}
