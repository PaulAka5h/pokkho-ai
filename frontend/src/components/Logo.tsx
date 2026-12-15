import Image from "next/image";
import Link from "next/link";
import { dictionaries, type Language } from "@/lib/i18n";

export function Logo({ language, href }: { language: Language; href?: string }) {
  const copy = dictionaries[language].brand;
  const content = (
    <span className="logo">
      <Image className="logo-mark" src="/brand/pokkhoai-icon.png" alt="" width={42} height={42} />
      <span className="logo-copy">
        <b>{copy.name}</b>
      </span>
    </span>
  );

  return href ? (
    <Link href={href} className="inline-flex no-underline">
      {content}
    </Link>
  ) : (
    content
  );
}
