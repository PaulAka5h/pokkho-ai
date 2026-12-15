// A mutation without a detail (add, confirm, edit, reject a fact) must still call the backend.
import assert from "node:assert/strict";
import { test } from "node:test";
import { runCall } from "../src/lib/api/runCall.ts";

test("the backend call runs when there is no detailOf (regression: optional call skipped it)", async () => {
  let calls = 0;
  const detail = await runCall(async () => {
    calls += 1;
    return { id: "fact" };
  });
  assert.equal(calls, 1);
  assert.equal(detail, undefined);
});

test("the backend call runs once and detailOf reads its result", async () => {
  let calls = 0;
  const detail = await runCall(async () => ({ facts_confirmed: 5 }), (value) => {
    calls += 1;
    return String(value.facts_confirmed);
  });
  assert.equal(detail, "5");
  assert.equal(calls, 1);
});

test("a failing call rejects, it is never turned into success", async () => {
  await assert.rejects(runCall(async () => {
    throw new Error("backend said no");
  }), /backend said no/);
});

test("no optional call takes the backend call as its argument anywhere in src", async () => {
  const { readdirSync, readFileSync, statSync } = await import("node:fs");
  const { join } = await import("node:path");
  const walk = (dir) => readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    return statSync(path).isDirectory() ? walk(path) : /\.(ts|tsx)$/.test(name) ? [path] : [];
  });
  const offenders = walk(new URL("../src", import.meta.url).pathname)
    .filter((file) => /\?\.\(\s*await\b/.test(readFileSync(file, "utf8")));
  assert.deepEqual(offenders, []);
});
