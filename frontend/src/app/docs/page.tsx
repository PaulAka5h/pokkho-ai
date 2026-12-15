import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";
import path from "node:path";
import Image from "next/image";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import DocsSidebar from "./DocsSidebar";
import DocsToolbar from "./DocsToolbar";
import { CaseFlowDiagram, SystemArchitectureDiagram } from "./Diagrams";
import styles from "./docs.module.css";

export const metadata = {
  title: { absolute: "PokkhoAI — Documentation" },
  description:
    "PokkhoAI documentation for judges: how the legal decision-support platform works, its features, responsible AI safeguards, security and limits.",
};

const DOCS_PATH = path.join(process.cwd(), "content", "judge-docs.md");

function initials(name: string): string {
  const words = name.split(/\s+/).filter(Boolean);
  if (words.length === 0) return "?";
  const first = words[0][0] ?? "";
  const last = words.length > 1 ? (words[words.length - 1][0] ?? "") : "";
  return `${first}${last}`.toUpperCase();
}

function localImageExists(src: string): boolean {
  if (!src.startsWith("/")) return false;
  return existsSync(path.join(process.cwd(), "public", src));
}

type Section = { id: string; title: string; content: string };

function slugify(text: string): string {
  return (
    text
      .toLowerCase()
      .replace(/[^\p{L}\p{N}]+/gu, "-")
      .replace(/^-+|-+$/g, "") || "section"
  );
}

function splitSections(markdown: string): Section[] {
  const sections: Section[] = [];
  const used = new Map<string, number>();
  let current: { id: string; title: string } | null = null;
  let lines: string[] = [];
  let inFence = false;

  const flush = () => {
    if (current) {
      sections.push({ ...current, content: lines.join("\n").trim() });
    }
  };

  for (const line of markdown.split(/\r?\n/)) {
    if (/^\s*(```|~~~)/.test(line)) {
      inFence = !inFence;
      lines.push(line);
      continue;
    }

    const match = inFence ? null : /^##\s+(.+?)\s*#*\s*$/.exec(line);
    if (match) {
      flush();

      const title = match[1].trim();
      const base = slugify(title);
      const seen = used.get(base) ?? 0;
      used.set(base, seen + 1);

      current = { id: seen === 0 ? base : `${base}-${seen}`, title };
      lines = [];
      continue;
    }

    lines.push(line);
  }

  flush();
  return sections;
}

const introComponents: Components = {
  p: ({ children }) => <p className={styles.introLead}>{children}</p>,
  a: ({ href, children }) => (
    <a className={styles.introLink} href={href}>
      {children}
    </a>
  ),
  strong: ({ children }) => <strong className={styles.introStrong}>{children}</strong>,
  em: ({ children }) => <em className={styles.introEm}>{children}</em>,
};

const bodyComponents: Components = {
  h2: ({ children }) => <h2 className={styles.h2}>{children}</h2>,
  h3: ({ children }) => <h3 className={styles.h3}>{children}</h3>,
  h4: ({ children }) => <h4 className={styles.h4}>{children}</h4>,
  p: ({ children }) => <p className={styles.para}>{children}</p>,
  ul: ({ children }) => <ul className={styles.list}>{children}</ul>,
  ol: ({ children }) => <ol className={styles.ordered}>{children}</ol>,
  li: ({ children }) => <li className={styles.listItem}>{children}</li>,
  a: ({ href, children }) => (
    <a className={styles.link} href={href}>
      {children}
    </a>
  ),
  strong: ({ children }) => <strong className={styles.strong}>{children}</strong>,
  em: ({ children }) => <em className={styles.em}>{children}</em>,
  blockquote: ({ children }) => <blockquote className={styles.blockquote}>{children}</blockquote>,
  hr: () => <hr className={styles.hr} />,
  pre: ({ children }) => <pre className={styles.pre}>{children}</pre>,
  code: ({ children }) => <code className={styles.code}>{children}</code>,
  img: ({ src, alt }) => {
    const label = alt ?? "";
    if (typeof src !== "string" || !localImageExists(src)) {
      return (
        <span className={styles.imageFallback} role="img" aria-label={label}>
          {initials(label)}
        </span>
      );
    }
    return <Image className={styles.img} src={src} alt={label} width={56} height={56} />;
  },
  table: ({ children }) => (
    <div className={styles.tableWrap}>
      <table className={styles.table}>{children}</table>
    </div>
  ),
  th: ({ children }) => <th className={styles.th}>{children}</th>,
  td: ({ children }) => <td className={styles.td}>{children}</td>,
};

export default async function DocsPage() {
  const markdown = await readFile(DOCS_PATH, "utf8");

  const firstHeading = /^##\s/m.exec(markdown)?.index ?? markdown.length;
  const intro = markdown.slice(0, firstHeading).trimEnd();
  const introTitle = /^#\s+(.+?)\s*#*\s*$/m.exec(intro)?.[1] ?? "PokkhoAI";
  const introBody = intro.replace(/^#\s+.+?\s*#*\s*$/m, "").trim();
  const body = markdown.slice(firstHeading);
  const sections = splitSections(body);
  const howItWorks = sections.find((section) => section.id === "how-it-works");
  const howItWorksBody = howItWorks?.content.replace(/```[\s\S]*?```\s*/, "") ?? "";
  const howItWorksTableStart = howItWorksBody.search(/^\|/m);
  const howItWorksIntro =
    howItWorksTableStart === -1 ? howItWorksBody.trim() : howItWorksBody.slice(0, howItWorksTableStart).trim();
  const howItWorksTable = howItWorksTableStart === -1 ? "" : howItWorksBody.slice(howItWorksTableStart);
  const navigationSections = sections.map(({ id, title }) => ({ id, title }));

  return (
    <>
      <main className={styles.page}>
        <DocsToolbar sections={navigationSections} />

        <div className={styles.statsBar}>
          <ul className={styles.stats} aria-label="PokkhoAI at a glance">
            <li className={styles.statCard}>
              <span className={styles.statValue}>1,176</span>
              <span className={styles.statLabel}>Acts</span>
            </li>
            <li className={styles.statCard}>
              <span className={styles.statValue}>39,587</span>
              <span className={styles.statLabel}>searchable chunks</span>
            </li>
            <li className={styles.statCard}>
              <span className={styles.statValue}>85%</span>
              <span className={styles.statLabel}>top-10 retrieval</span>
              <span className={styles.statNote}>test of 22 Nov 2026, 60 queries</span>
            </li>
          </ul>
        </div>

        <div className={styles.introBlock}>
          <div className={styles.introInner}>
            <h1 className={styles.introTitle}>{introTitle}</h1>
            <ReactMarkdown remarkPlugins={[remarkGfm]} components={introComponents}>
              {introBody}
            </ReactMarkdown>
          </div>
        </div>

        <div className={styles.layout}>
          <DocsSidebar sections={navigationSections} />

          <article className={styles.article}>
            {sections.map((section, index) => (
              <section key={section.id} id={section.id} className={styles.section}>
                <span className={styles.tab} aria-hidden="true">
                  {String(index + 1).padStart(2, "0")}
                </span>
                <h2 className={styles.h2}>{section.title}</h2>
                {section.id === "how-it-works" ? (
                  <>
                    {howItWorksIntro ? (
                      <ReactMarkdown remarkPlugins={[remarkGfm]} components={bodyComponents}>
                        {howItWorksIntro}
                      </ReactMarkdown>
                    ) : null}
                    <div className={styles.diagrams}>
                      <CaseFlowDiagram />
                      <SystemArchitectureDiagram />
                    </div>
                    {howItWorksTable ? (
                      <ReactMarkdown remarkPlugins={[remarkGfm]} components={bodyComponents}>
                        {howItWorksTable}
                      </ReactMarkdown>
                    ) : null}
                  </>
                ) : (
                  <ReactMarkdown remarkPlugins={[remarkGfm]} components={bodyComponents}>
                    {section.content}
                  </ReactMarkdown>
                )}
              </section>
            ))}
          </article>
        </div>
      </main>

      <footer className={styles.docsFooter}>
        <p>Legal information, not legal advice.</p>
        <nav aria-label="Documentation resources">
          <a href="https://github.com/PaulAka5h/pokkho-ai" target="_blank" rel="noopener noreferrer">
            Source code
          </a>
          <a href="https://pokkhoai-api.onrender.com/docs" target="_blank" rel="noopener noreferrer">
            API reference
          </a>
          <a href="/docs/export.md" download="pokkhoai-docs.md">
            Markdown
          </a>
        </nav>
      </footer>
    </>
  );
}
