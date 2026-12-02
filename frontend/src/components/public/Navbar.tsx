"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { logout, watchSession } from "@/lib/auth";
import { ArrowRight, LayoutDashboard, LogOut, Menu, Sparkles, X } from "lucide-react";

interface User {
  full_name: string;
  email?: string | null;
  username?: string | null;
  role?: string;
}

const navLinks = [
  { label: "Platform", href: "/services" },
  { label: "How it works", href: "/how-it-works" },
  { label: "Resources", href: "/resources" },
  { label: "About", href: "/about" },
  { label: "Contact", href: "/contact" },
];

/** The Trialshopy logo mark, shared by the public header and footer. */
export function LogoMark({ size = 18 }: { size?: number }) {
  return <span className="site-logo" aria-hidden="true"><Sparkles size={size} strokeWidth={2} /></span>;
}

export default function Navbar() {
  const router = useRouter();
  const pathname = usePathname();
  const [user, setUser] = useState<User | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [isVisible, setIsVisible] = useState(true);
  const lastScrollY = useRef(0);
  const isVisibleRef = useRef(true);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const unsubscribe = watchSession(session => setUser(session?.user ?? null));
    const handleClickOutside = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) setMenuOpen(false);
    };
    const handleKey = (event: KeyboardEvent) => { if (event.key === "Escape") { setMenuOpen(false); setMobileOpen(false); } };
    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      unsubscribe();
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, []);

  // Hide while scrolling down, reveal on the way back up; always visible near the top.
  useEffect(() => {
    lastScrollY.current = window.scrollY;
    const handleScroll = () => {
      const current = window.scrollY;
      if (current < 60) {
        if (!isVisibleRef.current) { isVisibleRef.current = true; setIsVisible(true); }
        lastScrollY.current = current;
        return;
      }
      const difference = current - lastScrollY.current;
      if (difference > 6) {
        if (isVisibleRef.current) { isVisibleRef.current = false; setIsVisible(false); setMenuOpen(false); setMobileOpen(false); }
        lastScrollY.current = current;
      } else if (difference < -6) {
        if (!isVisibleRef.current) { isVisibleRef.current = true; setIsVisible(true); }
        lastScrollY.current = current;
      }
    };
    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => window.removeEventListener("scroll", handleScroll);
  }, []);

  const dashboardLink = ["super_admin", "admin", "faculty"].includes(user?.role?.toLowerCase() ?? "") ? "/admin" : "/dashboard";
  const initials = (name: string) => name?.trim().split(" ").filter(Boolean).map(part => part[0]).slice(0, 2).join("").toUpperCase() || "U";
  const isCurrent = (href: string) => pathname === href || pathname.startsWith(href + "/");

  const handleLogout = async () => {
    await logout();
    setUser(null);
    setMenuOpen(false);
    setMobileOpen(false);
    router.push("/");
  };

  return (
    <header className={`site-header ${isVisible ? "" : "is-hidden"}`}>
      <nav className="mk-container site-nav" aria-label="Main">
        <Link href="/" className="site-brand" aria-label="Trialshopy home">
          <LogoMark />
          <span className="site-wordmark">Trialshopy</span>
        </Link>

        <div className="site-links">
          {navLinks.map(link => (
            <Link key={link.href} href={link.href} className="site-link" aria-current={isCurrent(link.href) ? "page" : undefined}>{link.label}</Link>
          ))}
        </div>

        <div className="site-actions" ref={menuRef}>
          {user ? (
            <div className="relative">
              <button onClick={() => setMenuOpen(!menuOpen)} className="site-account" aria-expanded={menuOpen} aria-haspopup="menu">
                <span className="site-avatar">{initials(user.full_name)}</span>
                <span className="max-w-32 truncate">{user.full_name}</span>
              </button>
              {menuOpen && (
                <div className="site-menu" role="menu">
                  <div className="border-b border-[var(--ink-150)] px-3 pb-3 pt-2">
                    <p className="truncate text-sm font-semibold text-[var(--ink-900)]">{user.full_name}</p>
                    <p className="mt-0.5 truncate text-xs text-[var(--ink-500)]">{user.email ?? (user.username ? "@" + user.username : "")}</p>
                  </div>
                  <div className="pt-1">
                    <Link href={dashboardLink} role="menuitem" onClick={() => setMenuOpen(false)} className="site-menu-item"><LayoutDashboard size={16} aria-hidden="true" />My Dashboard</Link>
                    <button onClick={handleLogout} role="menuitem" className="site-menu-item is-danger"><LogOut size={16} aria-hidden="true" />Sign Out</button>
                  </div>
                </div>
              )}
            </div>
          ) : (
            <>
              <Link href="/login" className="site-signin">Login</Link>
              <Link href="/register" className="site-cta">Get Started <ArrowRight size={15} aria-hidden="true" /></Link>
            </>
          )}
        </div>

        <button onClick={() => setMobileOpen(!mobileOpen)} className="site-burger" aria-label="Toggle navigation" aria-expanded={mobileOpen}>
          {mobileOpen ? <X size={20} /> : <Menu size={20} />}
        </button>
      </nav>

      {mobileOpen && (
        <div className="site-mobile">
          <div className="mk-container !px-0">
            {navLinks.map(link => (
              <Link key={link.href} href={link.href} onClick={() => setMobileOpen(false)} className="site-link" aria-current={isCurrent(link.href) ? "page" : undefined}>{link.label}</Link>
            ))}
            <div className="mt-4 grid gap-2 border-t border-white/10 pt-4">
              {user ? (
                <>
                  <Link href={dashboardLink} onClick={() => setMobileOpen(false)} className="button-light w-full">My Dashboard</Link>
                  <button onClick={handleLogout} className="button-ghost-light w-full">Sign Out</button>
                </>
              ) : (
                <div className="grid grid-cols-2 gap-2">
                  <Link href="/login" className="button-ghost-light">Login</Link>
                  <Link href="/register" className="button-light">Get Started</Link>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </header>
  );
}
