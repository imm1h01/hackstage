import assert from "node:assert/strict";
import test from "node:test";
import { labelCountryOf } from "../src/lib/label-market.js";

test("the label's country comes from the profile's primary market in English or Romanian", () => {
  assert.equal(labelCountryOf({ primaryMarket: "Romania" }), "RO");
  assert.equal(labelCountryOf({ primaryMarket: "România" }), "RO");
  assert.equal(labelCountryOf({ primaryMarket: "de" }), "DE");
  assert.equal(labelCountryOf({ primaryMarket: "UK" }), "GB");
  // A region names no single country, so lists are not limited.
  assert.equal(labelCountryOf({ primaryMarket: "Europe" }), null);
  assert.equal(labelCountryOf(null), null);
});
