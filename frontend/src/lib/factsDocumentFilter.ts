export const MANUAL_FACT_FILTER = "__manual__";

export function factsDocumentFilter(search: string, documentIds: readonly string[]): string {
  const selected = new URLSearchParams(search).get("document") ?? "all";
  return selected === "all" || selected === MANUAL_FACT_FILTER || documentIds.includes(selected)
    ? selected
    : "all";
}

export function withFactsDocumentFilter(search: string, selected: string): string {
  const params = new URLSearchParams(search);
  if (selected === "all") params.delete("document");
  else params.set("document", selected);
  const query = params.toString();
  return query ? `?${query}` : "";
}
