import type { ReactNode } from "react";
import PublicLayout from "./PublicLayout";
import { Eyebrow, NightBackdrop } from "./sections";

export type LegalSection = { title: string; body: (string | string[])[] };
const anchor = (title: string) => title.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");

/** Shared layout for the privacy notice and terms: short night band, contents rail, readable prose. */
export default function LegalPage({ eyebrow, title, updated, intro, sections, footer }: {
  eyebrow: string; title: string; updated?: string; intro: string; sections: LegalSection[]; footer?: ReactNode;
}) {
  return <PublicLayout>
    <section className="mk-intro">
      <NightBackdrop />
      <div className="mk-container pb-16 pt-[calc(68px+56px)] sm:pb-20 sm:pt-[calc(68px+80px)]">
        <Eyebrow>{eyebrow}</Eyebrow>
        <h1 className="!text-[clamp(2.25rem,4.6vw,3.5rem)]">{title}</h1>
        <p className="mk-lead">{intro}</p>
        {updated && <p className="mt-6 text-sm text-white/55">Last updated {updated}</p>}
      </div>
    </section>
    <section className="mk-section is-tight">
      <div className="mk-container grid gap-12 lg:grid-cols-[220px_1fr] lg:gap-16">
        <nav aria-label="On this page" className="hidden lg:block">
          <div className="sticky top-28"><p className="section-label">On this page</p>
            <ul className="mt-4 space-y-1 border-l border-[var(--ink-200)]">{sections.map(s => <li key={s.title}><a href={`#${anchor(s.title)}`} className="-ml-px block border-l border-transparent py-1.5 pl-4 text-sm text-[var(--ink-500)] transition hover:border-[var(--brand-500)] hover:text-[var(--ink-900)]">{s.title}</a></li>)}</ul>
          </div>
        </nav>
        <div className="legal-prose">
          {sections.map(section => <div key={section.title} id={anchor(section.title)} className="scroll-mt-28">
            <h2>{section.title}</h2>
            {section.body.map((part, index) => Array.isArray(part)
              ? <ul key={index}>{part.map(item => <li key={item}>{item}</li>)}</ul>
              : <p key={index}>{part}</p>)}
          </div>)}
          {footer}
        </div>
      </div>
    </section>
  </PublicLayout>;
}
