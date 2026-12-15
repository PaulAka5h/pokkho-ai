import assert from "node:assert/strict";
import { test } from "node:test";
import {
  caseCountsByClientProfile,
  casesForClientProfile,
} from "../src/lib/api/clientCaseLookup.ts";

test("returns only lawyer-visible cases with a membership for this client profile", () => {
  const cases = [{ id: "case-a" }, { id: "case-b" }, { id: "case-c" }];
  const memberships = [
    { case_id: "case-a", client_profile_id: "client-a", role: "client" },
    { case_id: "case-b", client_profile_id: "client-b", role: "client" },
    { case_id: "case-c", client_profile_id: "client-a", role: "team_lawyer" },
    { case_id: "case-outside", client_profile_id: "client-a", role: "client" },
  ];

  assert.deepEqual(
    casesForClientProfile(cases, memberships, "client-a"),
    [cases[0]],
  );
});

test("counts unique visible cases per client profile", () => {
  const cases = [{ id: "case-a" }, { id: "case-b" }, { id: "case-c" }];
  const memberships = [
    { case_id: "case-a", client_profile_id: "client-a", role: "client" },
    { case_id: "case-a", client_profile_id: "client-a", role: "client" },
    { case_id: "case-b", client_profile_id: "client-a", role: "client" },
    { case_id: "case-b", client_profile_id: "client-b", role: "client" },
    { case_id: "case-c", client_profile_id: "client-a", role: "team_lawyer" },
    { case_id: "case-outside", client_profile_id: "client-a", role: "client" },
  ];

  assert.deepEqual(
    [...caseCountsByClientProfile(cases, memberships)],
    [
      ["client-a", 2],
      ["client-b", 1],
    ],
  );
});
