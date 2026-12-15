import { readFile } from "node:fs/promises";
import path from "node:path";

const DOCS_PATH = path.join(process.cwd(), "content", "judge-docs.md");

export async function GET(): Promise<Response> {
  const markdown = await readFile(DOCS_PATH, "utf8");
  return new Response(markdown, {
    headers: {
      "Content-Type": "text/markdown; charset=utf-8",
      "Content-Disposition": 'attachment; filename="pokkhoai-docs.md"',
    },
  });
}
