import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { searchDocs } from "../src/app/docs/search.ts";

const docsFile = (name) =>
  readFileSync(new URL(`../src/app/docs/${name}`, import.meta.url), "utf8");

test("docs search matches section titles and body text without returning empty-query results", () => {
  const sections = [
    { id: "security", title: "Security", text: "Documents stay private and access is scoped." },
    { id: "limits", title: "Current limits", text: "The prototype does not replace a lawyer." },
  ];

  assert.deepEqual(searchDocs("  SECURITY ", sections).map(({ id }) => id), ["security"]);
  assert.deepEqual(searchDocs("replace a lawyer", sections).map(({ id }) => id), ["limits"]);
  assert.deepEqual(searchDocs("", sections), []);
});

test("docs search lives in the toolbar and the page offers exports and footer links", () => {
  const sidebar = docsFile("DocsSidebar.tsx");
  assert.doesNotMatch(sidebar, /type="search"|Search sections/);

  const toolbar = docsFile("DocsToolbar.tsx");
  assert.match(toolbar, /type="search"/);
  assert.match(toolbar, /Search the docs/);
  assert.match(toolbar, /onChange=/);
  assert.match(toolbar, /searchDocs/);
  assert.match(toolbar, /Save as PDF/);
  assert.match(toolbar, /window\.print\(\)/);
  assert.match(toolbar, /\/docs\/export\.md/);

  const page = docsFile("page.tsx");
  assert.ok(page.lastIndexOf("<footer") > page.lastIndexOf("</main>"));
  assert.match(page, /Legal information, not legal advice\./);
  assert.match(page, /https:\/\/github\.com\/PaulAka5h\/pokkho-ai/);
  assert.match(page, /https:\/\/pokkhoai-api\.onrender\.com\/docs/);
  assert.match(page, /\/docs\/export\.md/);

  const markdownRoute = docsFile("export.md/route.ts");
  assert.match(markdownRoute, /judge-docs\.md/);
  assert.match(markdownRoute, /Content-Disposition/);
  assert.match(markdownRoute, /attachment/);
});
