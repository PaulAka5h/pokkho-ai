// Security: /lawyer/* requires the lawyer role and /client/* the client role (src/proxy.ts).
import assert from "node:assert/strict";
import { test } from "node:test";
import { routeDecision } from "../src/lib/routeAccess.ts";

const lawyer = { role: "lawyer", passwordChangeRequired: false };
const client = { role: "client", passwordChangeRequired: false };

test("a client session cannot open lawyer pages, route handlers or actions", () => {
  for (const path of ["/lawyer/dashboard", "/lawyer/matters/abc", "/lawyer/matters/abc/hearings/h/summary/pdf", "/lawyer"]) {
    assert.deepEqual(routeDecision(path, client), { action: "redirect", to: "/client/dashboard" }, path);
  }
});

test("a lawyer session cannot open client pages or downloads", () => {
  for (const path of ["/client/dashboard", "/client/summaries/s1", "/client/documents/d1/download", "/client/set-password"]) {
    assert.deepEqual(routeDecision(path, lawyer), { action: "redirect", to: "/lawyer/dashboard" }, path);
  }
});

test("each portal opens for its own role", () => {
  assert.deepEqual(routeDecision("/lawyer/matters", lawyer), { action: "next" });
  assert.deepEqual(routeDecision("/client/dashboard/", client), { action: "next" });
});

test("no session goes to that portal's login; login pages stay public", () => {
  assert.deepEqual(routeDecision("/lawyer/settings", null), { action: "redirect", to: "/lawyer/login" });
  assert.deepEqual(routeDecision("/client/summaries/x/pdf", null), { action: "redirect", to: "/client/login" });
  for (const path of ["/lawyer/login", "/lawyer/signup", "/lawyer/forgot-password", "/lawyer/reset-password", "/client/login", "/client/accept"]) {
    assert.deepEqual(routeDecision(path, null), { action: "next" }, path);
    assert.deepEqual(routeDecision(path, path.startsWith("/lawyer") ? client : lawyer), { action: "next" }, path);
  }
  assert.deepEqual(routeDecision("/", null), { action: "next" });
});

test("logged-in users leave the public landing page for their dashboard", () => {
  assert.deepEqual(routeDecision("/", lawyer), { action: "redirect", to: "/lawyer/dashboard" });
  assert.deepEqual(routeDecision("/", client), { action: "redirect", to: "/client/dashboard" });
});

test("a client with a temporary password can only open set-password", () => {
  const pending = { role: "client", passwordChangeRequired: true };
  assert.deepEqual(routeDecision("/client/set-password", pending), { action: "next" });
  assert.deepEqual(routeDecision("/client/dashboard", pending), { action: "redirect", to: "/client/set-password" });
  assert.deepEqual(routeDecision("/lawyer/dashboard", pending), { action: "redirect", to: "/client/set-password" });
});

test("admin pages need an admin session; admins cannot open lawyer or client pages", () => {
  const admin = { role: "admin", passwordChangeRequired: false };
  assert.deepEqual(routeDecision("/admin/verifications", admin), { action: "next" });
  assert.deepEqual(routeDecision("/admin/verifications/v1/files/f1", admin), { action: "next" });
  assert.deepEqual(routeDecision("/admin/verifications", null), { action: "redirect", to: "/admin/login" });
  assert.deepEqual(routeDecision("/admin/login", null), { action: "next" });
  for (const viewer of [lawyer, client]) {
    assert.equal(routeDecision("/admin/verifications", viewer).action, "redirect");
    assert.notEqual(routeDecision("/admin/verifications", viewer).to, "/admin/verifications");
  }
  assert.deepEqual(routeDecision("/lawyer/dashboard", admin), { action: "redirect", to: "/admin/verifications" });
  assert.deepEqual(routeDecision("/client/dashboard", admin), { action: "redirect", to: "/admin/verifications" });
});
