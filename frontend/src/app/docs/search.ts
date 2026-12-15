export type SearchableSection = { id: string; title: string; text: string };
export type DocsSearchResult = { id: string; title: string; snippet: string };

function makeSnippet(text: string, matchIndex: number, matchLength: number): string {
  const start = Math.max(0, matchIndex - 45);
  const end = Math.min(text.length, matchIndex + matchLength + 75);
  return `${start > 0 ? "…" : ""}${text.slice(start, end).trim()}${end < text.length ? "…" : ""}`;
}

export function searchDocs(query: string, sections: SearchableSection[]): DocsSearchResult[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return [];

  return sections.flatMap(({ id, title, text }) => {
    const matchIndex = text.toLowerCase().indexOf(needle);
    if (matchIndex === -1 && !title.toLowerCase().includes(needle)) return [];

    return [{
      id,
      title,
      snippet: matchIndex === -1 ? makeSnippet(text, 0, 0) : makeSnippet(text, matchIndex, needle.length),
    }];
  });
}
