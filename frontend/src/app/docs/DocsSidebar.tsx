"use client";

import { useEffect, useRef, useState, type MouseEvent } from "react";
import styles from "./docs.module.css";

type TocItem = { id: string; title: string };

type DocsSidebarProps = { sections: TocItem[] };

export default function DocsSidebar({ sections }: DocsSidebarProps) {
  const [activeId, setActiveId] = useState<string | null>(sections[0]?.id ?? null);
  const [open, setOpen] = useState(false);
  const progressRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    const visible = new Set<string>();
    const elements = sections
      .map((section) => document.getElementById(section.id))
      .filter((element): element is HTMLElement => element !== null);

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) visible.add(entry.target.id);
          else visible.delete(entry.target.id);
        }

        const current = sections.find((section) => visible.has(section.id));
        if (current) setActiveId(current.id);
      },
      { rootMargin: "-10% 0px -70% 0px", threshold: [0, 0.25, 0.5, 0.75, 1] },
    );

    elements.forEach((element) => observer.observe(element));
    return () => observer.disconnect();
  }, [sections]);

  useEffect(() => {
    const fill = progressRef.current;
    let frame = 0;

    const update = () => {
      frame = 0;
      const scrollable = document.documentElement.scrollHeight - window.innerHeight;
      const progress = scrollable > 0 ? Math.min(1, Math.max(0, window.scrollY / scrollable)) : 0;
      if (fill) fill.style.transform = `scaleX(${progress})`;
    };

    const onScroll = () => {
      if (!frame) frame = window.requestAnimationFrame(update);
    };

    update();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);

    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, []);

  const goTo = (event: MouseEvent<HTMLAnchorElement>, id: string) => {
    event.preventDefault();
    setOpen(false);
    setActiveId(id);

    const target = document.getElementById(id);
    if (!target) return;

    const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    target.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
    window.history.replaceState(null, "", `#${id}`);
  };

  return (
    <>
      <div className={styles.progressTrack} aria-hidden="true">
        <span ref={progressRef} className={styles.progressFill} />
      </div>

      <nav className={styles.sidebar} aria-labelledby="toc-heading">
        <button
          type="button"
          className={styles.tocToggle}
          aria-expanded={open}
          aria-controls="toc-panel"
          onClick={() => setOpen((value) => !value)}
        >
          <span>Contents</span>
          <span className={styles.tocToggleIcon} aria-hidden="true">
            {open ? "–" : "+"}
          </span>
        </button>

        <div
          id="toc-panel"
          className={open ? `${styles.tocPanel} ${styles.tocPanelOpen}` : styles.tocPanel}
        >
          <p className={styles.sidebarKicker}>Case file · Index</p>
          <h2 id="toc-heading" className={styles.sidebarTitle}>
            Contents
          </h2>

          <ol className={styles.tocList}>
            {sections.map((section, index) => {
              const active = section.id === activeId;
              return (
                <li key={section.id} className={styles.tocItem}>
                  <a
                    className={active ? `${styles.tocLink} ${styles.tocLinkActive}` : styles.tocLink}
                    href={`#${section.id}`}
                    aria-current={active ? "location" : undefined}
                    onClick={(event) => goTo(event, section.id)}
                  >
                    <span className={styles.tocIndex}>{String(index + 1).padStart(2, "0")}</span>
                    <span className={styles.tocText}>{section.title}</span>
                  </a>
                </li>
              );
            })}
          </ol>
        </div>
      </nav>
    </>
  );
}
