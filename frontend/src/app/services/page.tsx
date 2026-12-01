import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, BrainCircuit, Building2, ChartNoAxesCombined, Check, ClipboardCheck, Compass, FileText, Library, Map, MonitorSmartphone, QrCode, ShieldCheck, Users } from "lucide-react";
import PublicLayout from "@/components/public/PublicLayout";
import { CtaBand, PageIntro, SectionHeader } from "@/components/public/sections";

export const metadata: Metadata = {
  title: "The Trialshopy platform",
  description: "AI Mentor, assessments, skill gap analysis, career guidance, personalised roadmaps, learning resources, progress reports and institutional tools.",
};

const features = [
  { icon: BrainCircuit, name: "AI Mentor", tagline: "A tutor that adapts to you", points: ["Explains concepts simply, with analogies and step-by-step code walkthroughs", "Re-explains differently when you say you did not understand, then checks with a practice question", "Replies in English, Hindi or Hinglish; type or speak, and listen to answers", "Uses your assessed skills and roadmap, and cites approved sources when it relies on them"] },
  { icon: ClipboardCheck, name: "Assessments", tagline: "Find out where you stand", points: ["Diagnostics for programming, web, data, AI, maths, science, communication and careers", "Beginner and intermediate levels, saved drafts and question navigation", "Instant scoring with explanations for every answer", "Retake any time to see improvement"] },
  { icon: ChartNoAxesCombined, name: "Skill gap analysis", tagline: "Evidence, not guesses", points: ["Compares assessed levels with what a chosen career needs", "Unassessed skills are shown as unknown, never as zero", "Calculations are deterministic; AI only explains them", "Explains why each skill is flagged"] },
  { icon: Compass, name: "Career guidance", tagline: "Explore before you commit", points: ["Career descriptions with required skills and links to official occupation data", "Compare roles side by side against your evidence", "Younger learners can explore interests without choosing a career", "Recommendations show their reasoning"] },
  { icon: Map, name: "Personalised roadmaps", tagline: "A plan you can follow", points: ["Milestones ordered by your biggest gaps and weekly hours", "Linked resources and reassessment checkpoints", "Track progress and set a review date", "New versions keep your history"] },
  { icon: Library, name: "Learning resources", tagline: "Curated, checked, free first", points: ["Official documentation, open courses and practice sites", "Search and filter by topic, level and format", "Recommended resources for your gaps", "Links are checked; costs are stated honestly"] },
  { icon: FileText, name: "Progress reports", tagline: "Proof of progress", points: ["PDF report of assessments, skills, milestones and activity", "Self-reported, verified and assessed information kept separate", "Open your roadmap on a phone with a time-limited, revocable QR link", "Download or delete your data whenever you want"] },
];

const institution = [
  { icon: ShieldCheck, title: "Academic verification", text: "Learners upload marksheets or ID cards; faculty and administrators verify or reject them with reasons. Students can never verify themselves." },
  { icon: Users, title: "Faculty portal", text: "Faculty see only learners in their assigned departments, review evidence and answer requests for human support." },
  { icon: Building2, title: "Administration", text: "A super administrator provisions administrator and faculty accounts with specific permissions. Every sensitive action is audited." },
  { icon: MonitorSmartphone, title: "Smart campus kiosk", text: "A touch-friendly kiosk mode for campus use with session timeouts, consent prompts and device health monitoring." },
];

export default function ServicesPage() {
  return (
    <PublicLayout>
      <PageIntro eyebrow="The platform" title="Everything you need to learn," highlight="in one connected place."
        description="Seven tools that share one understanding of you: what you want, what you have shown you can do, and what to do next."
        aside={<div className="grid grid-cols-2 gap-3">{features.slice(0, 4).map(({ icon: Icon, name, tagline }) => <a key={name} href={`#${name.toLowerCase().replace(/\s+/g, "-")}`} className="rounded-2xl border border-[#e3e7ef] bg-white/90 p-4 shadow-[0_14px_40px_-30px_rgba(30,22,70,.4)] transition hover:-translate-y-1 hover:border-[#ddd3f6]"><span className="icon-chip"><Icon size={18} aria-hidden="true" /></span><p className="mt-4 text-sm font-semibold text-[#1b2232]">{name}</p><p className="mt-1 text-xs text-[#5b6578]">{tagline}</p></a>)}</div>}>
        <Link href="/register" className="button-primary">Try it free <ArrowRight size={16} /></Link>
      </PageIntro>

      <section className="bg-white py-16 sm:py-24">
        <div className="mx-auto max-w-7xl px-6 sm:px-8 lg:px-10">
          <SectionHeader eyebrow="For learners" title="Seven tools." emphasis="One learner profile." description="Each tool feeds the others: assessments sharpen your roadmap, your roadmap shapes your mentor’s advice, and your progress report shows the result." />
          <div className="mt-12 divide-y divide-[#e3e7ef] border-y border-[#e3e7ef]">
            {features.map(({ icon: Icon, name, tagline, points }, index) => <article id={name.toLowerCase().replace(/\s+/g, "-")} key={name} className="grid scroll-mt-28 gap-6 py-8 md:grid-cols-[.9fr_1.4fr] md:gap-12">
              <div className="flex items-start gap-4"><span className="capability-icon shrink-0"><Icon size={18} aria-hidden="true" /></span><div><p className="font-mono text-[11px] text-[#8a93a5]">0{index + 1} / 07</p><h3 className="mt-1 text-xl font-semibold tracking-[-.02em] text-[#1b2232]">{name}</h3><p className="mt-1 text-sm text-[#5b3cc4]">{tagline}</p></div></div>
              <ul className="grid gap-3 sm:grid-cols-2">{points.map(point => <li key={point} className="flex gap-2.5 text-sm leading-6 text-[#344054]"><Check size={16} className="mt-1 shrink-0 text-[#0e7c74]" aria-hidden="true" />{point}</li>)}</ul>
            </article>)}
          </div>
        </div>
      </section>

      <section className="bg-[#1b1640] py-16 text-white sm:py-24">
        <div className="mx-auto max-w-7xl px-6 sm:px-8 lg:px-10">
          <div className="grid gap-6 lg:grid-cols-[1fr_.7fr] lg:items-end"><div><p className="eyebrow !text-violet-200"><span aria-hidden="true" />For institutions</p><h2 className="mt-5 text-[clamp(2rem,4vw,3.2rem)] font-[560] leading-[1.06] tracking-[-.05em]">Support at scale, <em className="font-serif font-normal text-violet-200">with clear boundaries.</em></h2></div>
            <p className="max-w-lg text-sm leading-7 text-white/70">Colleges and universities can add verification, faculty mentoring and campus kiosks. Integrations with student information systems are planned; today records arrive by validated import.</p></div>
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {institution.map(({ icon: Icon, title, text }) => <article key={title} className="rounded-2xl border border-white/10 bg-white/[.04] p-6"><span className="flex h-10 w-10 items-center justify-center rounded-xl bg-white/10"><Icon size={18} aria-hidden="true" /></span><h3 className="mt-5 font-semibold">{title}</h3><p className="mt-2 text-sm leading-6 text-white/70">{text}</p></article>)}
          </div>
          <div className="mt-8 flex flex-wrap gap-3"><Link href="/contact" className="button-light">Talk to us about a pilot <ArrowRight size={16} /></Link><Link href="/staff/login" className="inline-flex min-h-12 items-center rounded-full border border-white/25 px-6 text-[13px] font-semibold transition hover:bg-white/10">Administration Login</Link></div>
        </div>
      </section>

      <section className="bg-white py-14">
        <div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-6 px-6 sm:px-8 md:flex-row md:items-center lg:px-10">
          <div className="flex items-start gap-4"><span className="icon-chip"><QrCode size={18} aria-hidden="true" /></span><div><h2 className="text-lg font-semibold text-[#1b2232]">Your data stays yours</h2><p className="mt-1 max-w-2xl text-sm leading-6 text-[#5b6578]">Share links expire and can be revoked, staff access is role-limited and audited, and you can export or delete your account from your profile.</p></div></div>
          <Link href="/privacy" className="text-link">Read the privacy notice <ArrowRight size={15} /></Link>
        </div>
      </section>

      <CtaBand title="See the platform" emphasis="from the inside." description="Create a free learner account. It takes about two minutes, and you can skip anything that does not apply to you."
        primary={{ href: "/register", label: "Create my account" }} secondary={{ href: "/how-it-works", label: "How it works" }} />
    </PublicLayout>
  );
}
