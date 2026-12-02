"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { ArrowRight } from "lucide-react";
import { LogoMark } from "./Navbar";

const footerLinks = {
  Platform: [
    { label: "Features", href: "/services" },
    { label: "How it works", href: "/how-it-works" },
    { label: "Learning resources", href: "/resources" },
    { label: "About us", href: "/about" },
  ],
  Account: [
    { label: "Create an account", href: "/register" },
    { label: "Sign in", href: "/login" },
    { label: "Staff sign-in", href: "/staff/login" },
    { label: "Contact us", href: "/contact" },
  ],
  Legal: [
    { label: "Privacy notice", href: "/privacy" },
    { label: "Terms of use", href: "/terms" },
  ],
};

export default function Footer() {
  const [currentYear, setCurrentYear] = useState<number | null>(null);
  useEffect(() => {
    // Resolve the year after hydration so static prerendering stays deterministic.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setCurrentYear(new Date().getFullYear());
  }, []);
  return (
    <footer className="site-footer">
      <div className="mk-container">
        <div className="site-footer-grid">
          <div>
            <Link href="/" className="site-brand" aria-label="Trialshopy home"><LogoMark /><span className="site-wordmark">Trialshopy</span></Link>
            <p className="mt-5 max-w-sm text-sm leading-7">A personal learning mentor for every student: find where you stand, follow a plan made for you, and get help the moment you are stuck.</p>
            <Link href="/register" className="button-light mt-7 !min-h-11 !text-[13.5px]">Start learning free <ArrowRight size={15} aria-hidden="true" /></Link>
          </div>
          {Object.entries(footerLinks).map(([heading, links]) => (
            <div key={heading}>
              <h3>{heading}</h3>
              <ul>{links.map(link => <li key={link.href}><Link href={link.href}>{link.label}</Link></li>)}</ul>
            </div>
          ))}
        </div>
        <div className="site-footer-bottom">
          <p>© {currentYear ?? "2026"} Trialshopy. All rights reserved.</p>
          <p>Made with care for every learner&apos;s journey.</p>
        </div>
      </div>
    </footer>
  );
}
