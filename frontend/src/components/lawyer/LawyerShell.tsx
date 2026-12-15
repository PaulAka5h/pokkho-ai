"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { signOut } from "@/app/actions";
import { Icon, type IconName } from "@/components/Icon";
import { LanguageToggle } from "@/components/LanguageToggle";
import { Avatar, lawyerPhotoUrl } from "@/components/Avatar";
import { Logo } from "@/components/Logo";
import { NotificationBell } from "@/components/lawyer/NotificationBell";
import type { LawyerProfile } from "@/lib/api/lawyer";
import type { NotificationList } from "@/lib/api/priorities";
import {
  dictionaries,
  numberFor,
  pick,
  type Language,
} from "@/lib/i18n";

type NavKey = "dashboard" | "today" | "matters" | "clients" | "settings";

const items: { key: NavKey; href: string; icon: IconName }[] = [
  { key: "dashboard", href: "/lawyer/dashboard", icon: "dashboard" },
  { key: "today", href: "/lawyer/today", icon: "calendar" },
  { key: "matters", href: "/lawyer/matters", icon: "briefcase" },
  { key: "clients", href: "/lawyer/clients", icon: "clients" },
  { key: "settings", href: "/lawyer/settings", icon: "settings" },
];

export function LawyerShell({
  language,
  profile,
  matterCount,
  notifications,
  children,
}: {
  language: Language;
  profile: LawyerProfile;
  matterCount: number;
  notifications: NotificationList;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const copy = dictionaries[language];
  const common = copy.common;
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const menuLabels =
    language === "bn"
      ? { profile: "আমার প্রোফাইল", logout: "লগ আউট" }
      : { profile: "My Profile", logout: "Log out" };

  useEffect(() => {
    if (!menuOpen) return;

    const handlePointerDown = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };

    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [menuOpen]);

  const isActive = (href: string) =>
    href === "/lawyer/dashboard" ? pathname === href : pathname.startsWith(href);

  return (
    <div className={`app-shell language-${language}`} lang={language}>
      <aside className="sidebar">
        <div className="sidebar-head">
          <Logo language={language} href="/lawyer/dashboard" />
        </div>
        <div className="side-section-label">{copy.nav.workspace}</div>
        <nav aria-label={copy.nav.workspace}>
          {items.map((item) => {
            const active = isActive(item.href);
            return (
              <Link
                key={item.key}
                href={item.href}
                className={active ? "active" : ""}
                aria-current={active ? "page" : undefined}
              >
                <Icon name={item.icon} size={19} />
                {copy.nav[item.key]}
                {item.key === "matters" ? (
                  <small>{numberFor(language, matterCount)}</small>
                ) : null}
              </Link>
            );
          })}
        </nav>
        <div className="sidebar-footer">
          <Avatar name={profile.name.en} src={lawyerPhotoUrl(profile.photoId)} size={32} />
          <span>
            <b>{pick(profile.name, language)}</b>
            <span>{pick(profile.firm, language)}</span>
            <small>{pick(profile.location, language)}</small>
          </span>
        </div>
      </aside>

      <div className="workspace">
        <header className="topbar">
          <div className="mobile-topbar-logo">
            <Logo language={language} href="/lawyer/dashboard" />
          </div>
          <div className="topbar-right">
            <LanguageToggle language={language} compact />
            <NotificationBell language={language} notifications={notifications} />
            <div className="user-meta">
              <div className="relative" ref={menuRef}>
                <button
                  type="button"
                  className="cursor-pointer border-0 bg-transparent p-0"
                  onClick={() => setMenuOpen((open) => !open)}
                  aria-haspopup="menu"
                  aria-expanded={menuOpen}
                  aria-label={menuLabels.profile}
                >
                  <Avatar name={profile.name.en} src={lawyerPhotoUrl(profile.photoId)} />
                </button>
                {menuOpen ? (
                  <div
                    role="menu"
                    className="absolute right-0 top-full z-50 w-44 rounded-xl border border-[color:var(--color-border)] bg-white p-2 pt-1 shadow-lg"
                  >
                    <Link
                      href="/profile"
                      role="menuitem"
                      onClick={() => setMenuOpen(false)}
                      className="flex min-h-10 w-full items-center gap-2 rounded-lg px-3 py-2 text-[11px] font-semibold text-[color:var(--color-text)] hover:bg-[#edf8f2] hover:text-[color:var(--color-deep)]"
                    >
                      <Icon name="user" size={16} />
                      {menuLabels.profile}
                    </Link>
                    <form action={signOut}>
                      <button
                        type="submit"
                        role="menuitem"
                        className="flex min-h-10 w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-[11px] font-semibold text-[color:var(--color-text)] hover:bg-[#edf8f2] hover:text-[color:var(--color-deep)]"
                      >
                        <Icon name="logout" size={16} />
                        {menuLabels.logout}
                      </button>
                    </form>
                  </div>
                ) : null}
              </div>
              <span>
                <b>{pick(profile.name, language)}</b>
                <small>{common.advocate}</small>
              </span>
            </div>
          </div>
        </header>
        <main className="main-content">{children}</main>
      </div>

      <nav className="bottom-nav" aria-label={copy.nav.workspace}>
        {items.map((item) => {
          const active = isActive(item.href);
          return (
            <Link
              key={item.key}
              href={item.href}
              className={active ? "active" : ""}
              aria-current={active ? "page" : undefined}
            >
              <Icon name={item.icon} size={20} />
              <span>{copy.nav[item.key]}</span>
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
