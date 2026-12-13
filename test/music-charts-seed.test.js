import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { createFileStore } from "../src/lib/music-charts/store.js";

const seed = fileURLToPath(new URL("../data/music-charts-seed", import.meta.url));

test("an empty serverless store reads the committed snapshot until a key is written", async () => {
  const directory = await mkdtemp(path.join(tmpdir(), "vybe-seed-"));
  try {
    const store = createFileStore(directory, { ephemeral: true, seed });
    assert.ok(await store.read("latest/deezer-global"));
    await store.write("latest/deezer-global", { replaced: true });
    assert.deepEqual(await store.read("latest/deezer-global"), { replaced: true });
    assert.equal(await createFileStore(directory).read("latest/apple-ro"), null);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
