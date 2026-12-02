import Link from "next/link";
import { ArrowRight } from "lucide-react";
import type { ReactNode } from "react";

/** Shared building blocks for the public pages: one design language, page-specific content. */
export function Eyebrow({ children }: { children: ReactNode; light?: boolean }) {
  return <p className="mk-eyebrow"><span aria-hidden="true" />{children}</p>;
}

/** Decorative night backdrop: aurora glow, fine grid and grain. */
export function NightBackdrop() {
  return <><div className="mk-aurora" aria-hidden="true" /><div className="mk-gridlines" aria-hidden="true" /><div className="mk-noise" aria-hidden="true" /></>;
}

export function PageIntro({ eyebrow, title, highlight, description, children, aside }: {
  eyebrow: string; title: string; highlight: string; description: string; children?: ReactNode; aside?: ReactNode;
}) {
  return <section className="mk-intro">
    <NightBackdrop />
    <div className={`mk-container mk-intro-inner ${aside ? "has-aside" : ""}`}>
      <div className="animate-rise">
        <Eyebrow>{eyebrow}</Eyebrow>
        <h1>{title} <span className="mk-em">{highlight}</span></h1>
        <p className="mk-lead">{description}</p>
        {children && <div className="mk-intro-actions">{children}</div>}
      </div>
      {aside}
    </div>
  </section>;
}

export function SectionHeader({ eyebrow, title, emphasis, description, align = "split", night = false }: {
  eyebrow: string; title: string; emphasis?: string; description?: string; align?: "split" | "left"; night?: boolean;
}) {
  return <div className={`mk-heading ${align === "split" ? "is-split" : "max-w-3xl"}`}>
    <div><Eyebrow>{eyebrow}</Eyebrow><h2 className="mk-h2">{title}{emphasis && <> <em className="mk-em">{emphasis}</em></>}</h2></div>
    {description && <p className={night ? "mk-lead" : "mk-lead"}>{description}</p>}
  </div>;
}

export function CtaBand({ title, emphasis, description, primary, secondary }: {
  title: string; emphasis: string; description: string; primary: { href: string; label: string }; secondary?: { href: string; label: string };
}) {
  return <section className="bg-white px-4 pb-20 pt-4 sm:px-8 sm:pb-28">
    <div className="mk-cta mx-auto max-w-[1200px]">
      <div className="mk-cta-inner">
        <div>
          <Eyebrow>Your next step</Eyebrow>
          <h2>{title} <span className="mk-em">{emphasis}</span></h2>
          <p>{description}</p>
        </div>
        <div className="mk-cta-actions">
          <Link href={primary.href} className="button-light">{primary.label} <ArrowRight size={16} aria-hidden="true" /></Link>
          {secondary && <Link href={secondary.href} className="button-ghost-light">{secondary.label}</Link>}
        </div>
      </div>
    </div>
  </section>;
}
