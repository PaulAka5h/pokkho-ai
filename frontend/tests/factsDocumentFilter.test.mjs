import assert from "node:assert/strict";
import { test } from "node:test";
import {
  factsDocumentFilter,
  withFactsDocumentFilter,
} from "../src/lib/factsDocumentFilter.ts";

test("the selected document is restored from the query string", () => {
  assert.equal(
    factsDocumentFilter("?tab=facts&document=doc-1", ["doc-1", "doc-2"]),
    "doc-1",
  );
});

test("updating the document filter preserves other query parameters", () => {
  assert.equal(
    withFactsDocumentFilter("?tab=facts&av=2", "doc-2"),
    "?tab=facts&av=2&document=doc-2",
  );
});

test("unknown documents fall back to all and selecting all removes the filter", () => {
  assert.equal(factsDocumentFilter("?document=deleted", ["doc-1"]), "all");
  assert.equal(withFactsDocumentFilter("?tab=facts&document=doc-1", "all"), "?tab=facts");
});
