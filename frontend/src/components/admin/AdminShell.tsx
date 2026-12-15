import type { ReactNode } from "react";
import { signOut } from "@/app/actions";
import { Icon } from "@/components/Icon";
import { LanguageToggle } from "@/components/LanguageToggle";
import { Logo } from "@/components/Logo";
import { dictionaries, type Language } from "@/lib/i18n";
import { initials } from "@/lib/initials";

/** A minimal top bar for the admin area (same look as the client portal). */
export function AdminShell({ language, name, children }: { language: Language; name: string; children: ReactNode }) {
  const copy = dictionaries[language];
  return (
    <div className={`client-shell language-${language}`} lang={language}>
      <header className="topbar">
        <Logo language={language} href="/admin/verifications" />
        <div className="topbar-right">
          <LanguageToggle language={language} compact />
          <div className="user-meta">
            <span className="avatar">{initials(name)}</span>
            <span>
              <b>{name}</b>
              <small>{copy.admin.portal}</small>
            </span>
          </div>
          <form action={signOut}>
            <button className="icon-button" type="submit" aria-label={copy.common.signOut}>
              <Icon name="logout" size={19} />
            </button>
          </form>
        </div>
      </header>
      <main className="main-content">{children}</main>
    </div>
  );
}
