import Link from "next/link";
import { ArrowRight } from "lucide-react";
import type { ReactNode } from "react";

/** Shared building blocks for the public pages: one design language, page-specific content. */
export function Eyebrow({ children, light = false }: { children: ReactNode; light?: boolean }) {
  return <p className={`eyebrow ${light ? "!text-violet-200" : ""}`}><span aria-hidden="true" />{children}</p>;
}

export function PageIntro({ eyebrow, title, highlight, description, children, aside }: {
  eyebrow: string; title: string; highlight: string; description: string; children?: ReactNode; aside?: ReactNode;
}) {
  return <section className="hero-shell relative overflow-hidden">
    <div className="hero-grid absolute inset-0" aria-hidden="true" />
    <div className="hero-orb hero-orb-one" aria-hidden="true" />
    <div className={`relative mx-auto grid max-w-7xl gap-10 px-6 py-14 sm:px-8 sm:py-20 lg:px-10 ${aside ? "lg:grid-cols-[1.1fr_.9fr] lg:items-center" : ""}`}>
      <div className="max-w-3xl animate-rise">
        <Eyebrow>{eyebrow}</Eyebrow>
        <h1 className="mt-6 text-[clamp(2.4rem,5.5vw,4.4rem)] font-[560] leading-[1.02] tracking-[-.055em] text-[#1b2232]">
          {title} <span className="font-serif font-normal italic tracking-[-.04em] text-[#5b3cc4]">{highlight}</span>
        </h1>
        <p className="mt-6 max-w-2xl text-base leading-8 text-[#344054] sm:text-lg">{description}</p>
        {children && <div className="mt-8 flex flex-col gap-3 sm:flex-row sm:items-center">{children}</div>}
      </div>
      {aside}
    </div>
  </section>;
}

export function SectionHeader({ eyebrow, title, emphasis, description, align = "split" }: {
  eyebrow: string; title: string; emphasis?: string; description?: string; align?: "split" | "left";
}) {
  return <div className={align === "split" ? "grid gap-6 lg:grid-cols-[1fr_.7fr] lg:items-end" : "max-w-3xl"}>
    <div><Eyebrow>{eyebrow}</Eyebrow><h2 className="section-title mt-5 text-[clamp(2rem,4.2vw,3.4rem)]">{title}{emphasis && <> <em>{emphasis}</em></>}</h2></div>
    {description && <p className={`max-w-lg text-sm leading-7 text-[#5b6578] ${align === "split" ? "pb-1" : "mt-5"}`}>{description}</p>}
  </div>;
}

export function CtaBand({ title, emphasis, description, primary, secondary }: {
  title: string; emphasis: string; description: string; primary: { href: string; label: string }; secondary?: { href: string; label: string };
}) {
  return <section className="px-5 pb-16 pt-4 sm:px-8 sm:pb-24 lg:px-10">
    <div className="cta-panel relative mx-auto max-w-7xl overflow-hidden rounded-[30px] px-7 py-12 sm:px-14 sm:py-14 lg:px-[76px]">
      <div className="cta-rings" aria-hidden="true" />
      <div className="relative grid gap-8 lg:grid-cols-[1fr_auto] lg:items-end">
        <div className="max-w-2xl"><Eyebrow light>Next step</Eyebrow>
          <h2 className="mt-5 font-serif text-[clamp(2.2rem,4.5vw,3.8rem)] leading-[1.04] tracking-[-.04em] text-white">{title} <i className="font-normal text-[#ddd3f6]">{emphasis}</i></h2>
          <p className="mt-4 max-w-xl leading-7 text-white/70">{description}</p></div>
        <div className="flex flex-col gap-3 sm:flex-row lg:flex-col">
          <Link href={primary.href} className="button-light">{primary.label} <ArrowRight size={16} /></Link>
          {secondary && <Link href={secondary.href} className="inline-flex min-h-12 items-center justify-center rounded-full border border-white/25 px-6 text-[13px] font-semibold text-white transition hover:bg-white/10">{secondary.label}</Link>}
        </div>
      </div>
    </div>
  </section>;
}
