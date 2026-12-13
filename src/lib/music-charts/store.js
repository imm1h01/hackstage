import { mkdir, readFile, rename, rm, writeFile } from "node:fs/promises";
import path from "node:path";
import { SCHEMA_VERSION, scopeIds, supportedTargets } from "./config.js";
import { upgradeHistory, upgradeSnapshot } from "./snapshot.js";

export class StoreError extends Error {
  constructor(message, cause) {
    super(message, { cause });
    this.name = "StoreError";
  }
}

const keyPattern = /^(?:meta|runs|(?:latest|history)\/[a-z]+-[a-z]+|scopes\/[a-z]+|catalog\/deezer-albums)$/;

export function storeKey(kind, value) {
  const key = value ? `${kind}/${value.replace(":", "-")}` : kind;
  if (!keyPattern.test(key)) throw new StoreError(`Invalid store key ${key}.`);
  return key;
}

function serialize(value) {
  return JSON.stringify(value);
}

/** Serialize read-modify-write updates per key inside one process. */
function keyedMutex() {
  const tails = new Map();
  return async (key, task) => {
    const previous = tails.get(key) ?? Promise.resolve();
    let release;
    const current = new Promise((resolve) => { release = resolve; });
    const tail = previous.then(() => current);
    tails.set(key, tail);
    await previous;
    try {
      return await task();
    } finally {
      release();
      if (tails.get(key) === tail) tails.delete(key);
    }
  };
}

export function createMemoryStore(initial = {}) {
  const values = new Map(Object.entries(initial).map(([key, value]) => [key, serialize(value)]));
  const exclusive = keyedMutex();
  return {
    kind: "memory",
    durable: false,
    async read(key) {
      storeKey(key);
      return values.has(key) ? JSON.parse(values.get(key)) : null;
    },
    async write(key, value) {
      storeKey(key);
      values.set(key, serialize(value));
    },
    async update(key, change) {
      return exclusive(key, async () => {
        const next = await change(values.has(key) ? JSON.parse(values.get(key)) : null);
        values.set(key, serialize(next));
        return next;
      });
    },
    describe: () => ({ kind: "memory", durable: false }),
  };
}

async function replaceFile(source, target) {
  for (let index = 0; ; index += 1) {
    try {
      return await rename(source, target);
    } catch (error) {
      // Windows can briefly lock a file that a reader has open.
      if (!["EPERM", "EBUSY", "EACCES"].includes(error.code) || index >= 4) throw error;
      await new Promise((resolve) => setTimeout(resolve, 40 * (index + 1)));
    }
  }
}

/** @param {string} directory @param {{ephemeral?: boolean, seed?: string}} [options] seed holds read-only documents used until a key is written. */
export function createFileStore(directory, { ephemeral = false, seed } = {}) {
  const root = path.resolve(directory);
  const exclusive = keyedMutex();
  const file = (key, base = root) => path.join(base, ...`${storeKey(key)}.json`.split("/"));
  async function read(key, base = root) {
    try {
      return JSON.parse(await readFile(file(key, base), "utf8"));
    } catch (error) {
      if (error.code === "ENOENT") return seed && base === root ? read(key, seed) : null;
      if (error instanceof SyntaxError) throw new StoreError(`Stored document ${key} is not valid JSON.`, error);
      throw new StoreError(`Could not read ${key} from the chart data directory.`, error);
    }
  }
  async function write(key, value) {
    const target = file(key);
    const temporary = `${target}.${process.pid}.${Date.now()}.tmp`;
    try {
      await mkdir(path.dirname(target), { recursive: true });
      await writeFile(temporary, serialize(value), "utf8");
      await replaceFile(temporary, target);
    } catch (error) {
      await rm(temporary, { force: true }).catch(() => {});
      throw new StoreError(`Could not write ${key} to the chart data directory.`, error);
    }
  }
  return {
    kind: "file",
    durable: !ephemeral,
    read,
    write,
    update: (key, change) => exclusive(key, async () => {
      const next = await change(await read(key));
      await write(key, next);
      return next;
    }),
    describe: () => ({ kind: "file", durable: !ephemeral, directory: ephemeral ? null : path.relative(process.cwd(), root) || "." }),
  };
}

/**
 * Bring stored documents to the current schema. Each step upgrades fields added in that version
 * and is safe to run repeatedly.
 */
export const migrations = [
  {
    version: 1,
    description: "Initialize chart storage metadata and fill fields missing from early snapshots and history points.",
    async apply(store) {
      for (const target of supportedTargets()) {
        const latestKey = storeKey("latest", target);
        const latest = await store.read(latestKey);
        if (latest && latest.schemaVersion !== SCHEMA_VERSION) await store.write(latestKey, upgradeSnapshot(latest));
        const historyKey = storeKey("history", target);
        const history = await store.read(historyKey);
        if (history && history.schemaVersion !== SCHEMA_VERSION) await store.write(historyKey, upgradeHistory(history));
      }
      for (const scope of scopeIds) {
        const key = storeKey("scopes", scope);
        const summary = await store.read(key);
        if (summary && summary.schemaVersion !== SCHEMA_VERSION) await store.write(key, null);
      }
    },
  },
];

export async function migrateStore(store, now = new Date()) {
  const meta = (await store.read("meta")) ?? { schemaVersion: 0, createdAt: now.toISOString(), applied: [] };
  if (meta.schemaVersion >= SCHEMA_VERSION) return meta;
  const applied = [...(meta.applied ?? [])];
  for (const migration of migrations.filter(({ version }) => version > meta.schemaVersion)) {
    await migration.apply(store);
    applied.push({ version: migration.version, description: migration.description, appliedAt: now.toISOString() });
  }
  const next = { ...meta, schemaVersion: SCHEMA_VERSION, applied, migratedAt: now.toISOString() };
  await store.write("meta", next);
  return next;
}

export async function createStoreFromEnv(env = process.env) {
  const configured = env.VYBE_CHARTS_STORE?.trim().toLowerCase();
  const credentials = env.VYBE_CHARTS_FIREBASE_CREDENTIALS?.trim();
  const kind = configured || (credentials ? "firebase" : "file");
  if (kind === "memory") return createMemoryStore();
  if (kind === "firebase") {
    const { createFirebaseStore } = await import("./firebase-store.js");
    return createFirebaseStore({
      databaseUrl: env.VYBE_CHARTS_FIREBASE_DATABASE_URL?.trim() || env.NEXT_PUBLIC_FIREBASE_DATABASE_URL?.trim(),
      credentials,
      environment: chartEnvironment(env),
    });
  }
  if (kind !== "file") throw new StoreError(`Unsupported VYBE_CHARTS_STORE value ${configured}.`);
  const serverless = env.VERCEL === "1";
  const directory = env.VYBE_CHARTS_DATA_DIR?.trim()
    || (serverless ? path.join("/tmp", "vybe-music-charts") : path.join(process.cwd(), ".vybe-data", "music-charts"));
  const ephemeral = serverless && !env.VYBE_CHARTS_DATA_DIR;
  // A fresh serverless instance starts from the committed chart snapshot instead of empty pages.
  const seed = ephemeral ? path.join(process.cwd(), "data", "music-charts-seed") : undefined;
  return createFileStore(directory, { ephemeral, seed });
}

export function chartEnvironment(env = process.env) {
  const value = (env.VYBE_CHARTS_ENVIRONMENT || env.VERCEL_ENV || (env.NODE_ENV === "production" ? "production" : "development")).trim().toLowerCase();
  return /^[a-z][a-z0-9-]{0,30}$/.test(value) ? value : "development";
}
