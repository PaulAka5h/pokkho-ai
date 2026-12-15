import type { ReactNode } from "react";
import styles from "./docs.module.css";

function ArrowDown() {
  return <span className={`${styles.arrow} ${styles.arrowDown}`} aria-hidden="true" />;
}

function ArrowRight() {
  return <span className={`${styles.arrow} ${styles.arrowRight}`} aria-hidden="true" />;
}

function ArrowLeft() {
  return <span className={`${styles.arrow} ${styles.arrowLeft}`} aria-hidden="true" />;
}

function HumanBox({ children }: { children: ReactNode }) {
  return (
    <div className={`${styles.box} ${styles.boxHuman}`}>
      <span>{children}</span>
      <span className={styles.humanTag}>Human check</span>
    </div>
  );
}

export function CaseFlowDiagram() {
  return (
    <figure className={styles.diagram}>
      <figcaption className={styles.diagramTitle}>Case flow</figcaption>

      <div className={styles.caseFlow}>
        <div className={`${styles.flowRow} ${styles.flowRowFirst}`}>
          <div className={styles.box}>Upload documents</div>
          <ArrowRight />
          <div className={styles.box}>Text extraction / OCR</div>
          <ArrowRight />
          <div className={styles.box}>Fact extraction</div>
          <ArrowRight />
          <HumanBox>Lawyer confirms facts</HumanBox>
        </div>

        <div className={styles.rowLinkRight}>
          <ArrowDown />
        </div>

        <div className={`${styles.flowRow} ${styles.flowRowSecond}`}>
          <div className={styles.box}>Cited analysis</div>
          <ArrowLeft />
          <div className={styles.box}>Strategy tree</div>
          <ArrowLeft />
          <div className={styles.box}>Client summary</div>
          <ArrowLeft />
          <HumanBox>Lawyer approves</HumanBox>
          <ArrowLeft />
          <div className={styles.box}>Client portal</div>
        </div>

        <div className={styles.branchWrap}>
          <div className={styles.branch}>
            <div className={styles.box}>Bangladesh statutes</div>
            <ArrowRight />
            <div className={styles.box}>Hybrid search</div>
          </div>
          <span className={`${styles.arrow} ${styles.arrowUp} ${styles.branchLink}`} aria-hidden="true" />
        </div>
      </div>
    </figure>
  );
}

export function SystemArchitectureDiagram() {
  return (
    <figure className={styles.diagram}>
      <figcaption className={styles.diagramTitle}>System architecture</figcaption>

      <div className={styles.architecture}>
        <div className={styles.box}>
          <span>Lawyer and client web app</span>
          <span className={styles.boxSub}>Next.js, Vercel</span>
        </div>

        <div className={styles.archArrow}>
          <ArrowDown />
        </div>

        <div className={styles.box}>
          <span>FastAPI backend and background worker</span>
          <span className={styles.boxSub}>Render</span>
        </div>

        <div className={styles.archArrow}>
          <ArrowDown />
        </div>

        <div className={styles.archRow}>
          <div className={styles.box}>
            <span>PostgreSQL + pgvector</span>
            <span className={styles.boxSub}>Neon</span>
          </div>
          <span className={`${styles.arrow} ${styles.arrowDown} ${styles.stackArrow}`} aria-hidden="true" />
          <div className={styles.box}>
            <span>File storage</span>
            <span className={styles.boxSub}>Backblaze B2</span>
          </div>
          <span className={`${styles.arrow} ${styles.arrowDown} ${styles.stackArrow}`} aria-hidden="true" />
          <div className={styles.box}>
            <span>AI providers</span>
            <span className={styles.boxSub}>Groq, OpenRouter, Gemini</span>
          </div>
        </div>
      </div>
    </figure>
  );
}
