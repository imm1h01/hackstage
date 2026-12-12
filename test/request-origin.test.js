import assert from "node:assert/strict";
import test from "node:test";
import { appOrigin, isAppOrigin } from "../src/lib/request-origin.js";

test("public deployment keeps redirects and protected origins on the configured HTTPS host", () => {
  const publicOrigin = "https://vybe.example.org";
  const request = {
    nextUrl: new URL("http://frontend:3000/api/session"),
    headers: new Headers({ origin: publicOrigin }),
  };
  assert.equal(appOrigin(request, publicOrigin), publicOrigin);
  assert.equal(isAppOrigin(request, publicOrigin), true);
  request.headers.set("origin", "https://other.example.org");
  assert.equal(isAppOrigin(request, publicOrigin), false);
  assert.equal(isAppOrigin(request, "http://"), false);
});

test("local development checks the actual app URL without a configured public host", () => {
  const request = { nextUrl: new URL("http://localhost:3000"), headers: new Headers({ origin: "http://localhost:3000" }) };
  assert.equal(isAppOrigin(request, ""), true);
  assert.equal(appOrigin(request, ""), "http://localhost:3000");
  request.headers.delete("origin");
  assert.equal(isAppOrigin(request, ""), false);
});
