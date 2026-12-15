"use client";

import Image from "next/image";
import Link from "next/link";
import { useEffect, useRef, useState, type ChangeEvent, type MouseEvent } from "react";
import { searchDocs, type DocsSearchResult } from "./search";
import styles from "./docs.module.css";

type TocItem = { id: string; title: string };
type DocsToolbarProps = { sections: TocItem[] };

export default function DocsToolbar({ sections }: DocsToolbarProps) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<DocsSearchResult[]>([]);
  const [exportOpen, setExportOpen] = useState(false);
  const searchRef = useRef<HTMLInputElement>(null);
  const exportRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setQuery("");
        setResults([]);
        setExportOpen(false);
        return;
      }

      if (event.key !== "/" || event.metaKey || event.ctrlKey || event.altKey) return;

      const target = event.target as HTMLElement | null;
      if (target?.tagName === "INPUT" || target?.tagName === "TEXTAREA" || target?.isContentEditable) return;

      event.preventDefault();
      searchRef.current?.focus();
    };

    const onPointerDown = (event: PointerEvent) => {
      if (!exportRef.current?.contains(event.target as Node)) setExportOpen(false);
    };

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("pointerdown", onPointerDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("pointerdown", onPointerDown);
    };
  }, []);

  const updateSearch = (event: ChangeEvent<HTMLInputElement>) => {
    const value = event.target.value;
    setQuery(value);

    const searchable = sections.map(({ id, title }) => ({
      id,
      title,
      text: (document.getElementById(id)?.textContent ?? "").replace(/\s+/g, " ").trim(),
    }));
    setResults(searchDocs(value, searchable));
  };

  const goTo = (event: MouseEvent<HTMLAnchorElement>, id: string) => {
    event.preventDefault();
    setQuery("");
    setResults([]);

    const target = document.getElementById(id);
    if (!target) return;

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    target.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
    window.history.replaceState(null, "", `#${id}`);
  };

  return (
    <header className={styles.toolbar}>
      <div className={styles.toolbarInner}>
        <div className={styles.brandGroup}>
          <Link className={styles.brandLink} href="/" aria-label="PokkhoAI documentation home">
            <Image src="/brand/pokkhoai-icon.png" alt="" width={36} height={36} priority />
            <span>PokkhoAI</span>
          </Link>
          <span className={styles.docsLabel}>docs</span>
        </div>

        <nav className={styles.toolbarActions} aria-label="Documentation tools">
          <div className={styles.toolbarSearch} role="search" aria-label="Documentation search">
            <svg aria-hidden="true" viewBox="0 0 24 24">
              <circle cx="10.8" cy="10.8" r="6.8" />
              <path d="m16 16 4.2 4.2" />
            </svg>
            <input
              ref={searchRef}
              type="search"
              className={styles.toolbarSearchInput}
              placeholder="Search the docs"
              aria-label="Search the docs"
              aria-controls="docs-search-results"
              value={query}
              onChange={updateSearch}
            />
            <kbd aria-hidden="true">/</kbd>
            <div
              id="docs-search-results"
              className={styles.searchResults}
              aria-live="polite"
              hidden={!query}
            >
              {results.length ? (
                <ol className={styles.tocList}>
                  {results.map((result) => (
                    <li key={result.id} className={styles.tocItem}>
                      <a
                        className={styles.searchResult}
                        href={`#${result.id}`}
                        onClick={(event) => goTo(event, result.id)}
                      >
                        <span className={styles.searchResultTitle}>{result.title}</span>
                        <span className={styles.searchSnippet}>{result.snippet}</span>
                      </a>
                    </li>
                  ))}
                </ol>
              ) : (
                <p className={styles.searchEmpty}>No sections match “{query.trim()}”.</p>
              )}
            </div>
          </div>

          <div className={styles.exportControl} ref={exportRef}>
            <button
              type="button"
              className={styles.exportAction}
              aria-expanded={exportOpen}
              aria-controls="docs-export-menu"
              onClick={() => setExportOpen((open) => !open)}
            >
              <svg aria-hidden="true" viewBox="0 0 24 24">
                <path d="M12 3v12m0 0 4-4m-4 4-4-4M5 18v3h14v-3" />
              </svg>
              <span>Export</span>
            </button>
            <div id="docs-export-menu" className={styles.exportMenu} hidden={!exportOpen}>
              <button
                type="button"
                onClick={() => {
                  setExportOpen(false);
                  window.print();
                }}
              >
                Save as PDF
              </button>
              <a href="/docs/export.md" download="pokkhoai-docs.md" onClick={() => setExportOpen(false)}>
                Download Markdown
              </a>
            </div>
          </div>

          <Link className={styles.openAppAction} href="/">
            Open the app
          </Link>
        </nav>
      </div>
    </header>
  );
}
