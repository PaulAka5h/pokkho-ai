"use client";

import type { Localized } from "@/lib/api/lawyerTypes";
import { pick, type Language } from "@/lib/i18n";

export function CaseTypeSelect({
  caseTypes,
  language,
  placeholder,
}: {
  caseTypes: Localized[];
  language: Language;
  placeholder: string;
}) {
  return (
    <select name="caseType" required defaultValue="">
      <option value="" disabled>
        {placeholder}
      </option>
      {caseTypes.map((caseType) => (
        <option key={caseType.en} value={pick(caseType, language)}>
          {pick(caseType, language)}
        </option>
      ))}
    </select>
  );
}
