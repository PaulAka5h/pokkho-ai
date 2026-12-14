import type { Precedent } from "@/lib/api/lawyerTypes";
import type { Language } from "@/lib/i18n";

const COPY = {
  en: {
    title: "Related Supreme Court judgments",
    none: "No precedent in knowledge base",
    hint: "Retrieved sources, not AI conclusions. Read the judgment before relying on it.",
    status:
      "Precedent status not verified (may be overruled) — check before relying",
    noDate: "Date not stated in judgment",
    pdf: "Court PDF",
    held: "Held",
    ratio: "Reasoning",
    division: { AD: "Appellate Division", HCD: "High Court Division" },
  },
  bn: {
    title: "সম্পর্কিত সুপ্রিম কোর্টের রায়",
    none: "জ্ঞানভান্ডারে কোনো নজির নেই",
    hint: "খুঁজে পাওয়া উৎস, এআই-এর সিদ্ধান্ত নয়। নির্ভর করার আগে রায়টি পড়ুন।",
    status:
      "নজিরের বর্তমান অবস্থা যাচাই করা হয়নি (বাতিল হয়ে থাকতে পারে) — নির্ভর করার আগে যাচাই করুন",
    noDate: "রায়ে তারিখ উল্লেখ নেই",
    pdf: "আদালতের PDF",
    held: "সিদ্ধান্ত",
    ratio: "যুক্তি",
    division: { AD: "আপিল বিভাগ", HCD: "হাইকোর্ট বিভাগ" },
  },
} as const;

/** Precedents pilot (lawyer only): short verified quotes with a link to the court's PDF. */
export function PrecedentList({
  precedents,
  searched,
  language,
}: {
  precedents: Precedent[];
  searched: boolean;
  language: Language;
}) {
  const copy = COPY[language];
  if (precedents.length === 0) {
    // Zero cards rather than a weak one; say so only when the search actually ran.
    return searched ? (
      <p className="mt-3 text-[9px] text-[color:var(--color-muted)]">
        {copy.none}
      </p>
    ) : null;
  }
  return (
    <section className="mt-4" aria-labelledby="precedents-title">
      <h4 id="precedents-title" className="text-[11px] font-semibold">
        {copy.title}
      </h4>
      <p className="text-[9px] text-[color:var(--color-muted)]">{copy.hint}</p>
      <ul className="mt-2 space-y-2">
        {precedents.map((precedent) => (
          <li
            key={precedent.judgmentId}
            className="rounded border border-[color:var(--color-border)] p-2"
          >
            <p className="text-[10px] font-semibold">
              {precedent.caseNumber} · {copy.division[precedent.division]} ·{" "}
              {precedent.judgmentDate ?? copy.noDate}
            </p>
            <p className="text-[9px] text-[color:var(--color-muted)]">
              {precedent.parties}
            </p>
            <blockquote className="mt-1 text-[10px]" lang="en">
              <span className="font-semibold">
                {precedent.quoteKind === "held" ? copy.held : copy.ratio}:{" "}
              </span>
              “{precedent.quote}”
            </blockquote>
            <p
              role="note"
              className="mt-1 text-[9px] font-semibold text-[#806b43]"
            >
              {copy.status}
            </p>
            <a
              className="mt-1 inline-block text-[10px] underline"
              href={precedent.sourceUrl}
              target="_blank"
              rel="noopener noreferrer"
            >
              {copy.pdf}
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}
