import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, BrainCircuit, ClipboardCheck, LineChart, ListChecks, Map, UserPlus, UsersRound } from "lucide-react";
import PublicLayout from "@/components/public/PublicLayout";
import { CtaBand, PageIntro, SectionHeader } from "@/components/public/sections";

export const metadata: Metadata = {
  title: "How Trialshopy works",
  description: "From registration to a personal roadmap: learner type, profile, diagnostic assessment, AI mentoring and progress tracking.",
};

const steps = [
  { icon: UserPlus, title: "Create your account", time: "1 minute", text: "Sign up with your email (or Google) and verify it. Students always register as learners; staff accounts are created separately by administrators." },
  { icon: UsersRound, title: "Choose your learner type", time: "10 seconds", text: "College or university, school, or independent learner. Your answer decides which questions come next, so nobody fills in forms that do not apply." },
  { icon: ListChecks, title: "Build your profile", time: "2 minutes", text: "Interests, goals and preferred language, plus only the background that fits you. Save and finish later at any point." },
  { icon: ClipboardCheck, title: "Take a diagnostic", time: "5 minutes", text: "Short assessments show your actual starting point. Every answer comes with an explanation, and results become skill evidence." },
  { icon: Map, title: "Get your roadmap", time: "Instant", text: "Trialshopy orders milestones by your largest gaps and the hours you have, and attaches checked resources to each one." },
  { icon: BrainCircuit, title: "Learn with your AI Mentor", time: "Any time", text: "Ask questions, paste code, or say “explain it more simply”. The mentor knows your level and roadmap, and can reply in Hinglish." },
  { icon: LineChart, title: "Track and improve", time: "Weekly", text: "Mark progress, reassess skills, and download a progress report that separates what you said, what staff verified and what you demonstrated." },
];

const rows: [string, string, string, string][] = [
  ["Academic details", "Institution, course, year, enrolment number", "Class and subjects only", "None required"],
  ["Verification", "Staff can verify institution and documents", "Not needed", "Not needed"],
  ["Getting started", "Course-linked diagnostics", "Age-appropriate maths, science and coding quizzes", "Diagnostics for the skills you choose"],
  ["Career guidance", "Role comparison and skill gaps", "Optional exploration, no pressure to choose", "Career-change and upskilling paths"],
  ["Safety", "Standard privacy controls", "Guardian consent for the AI Mentor and sharing", "Standard privacy controls"],
];

export default function HowItWorksPage() {
  return (
    <PublicLayout>
      <PageIntro eyebrow="How it works" title="From your first question" highlight="to visible progress."
        description="Seven steps, about ten minutes to get started. After that, Trialshopy keeps adapting as you learn.">
        <Link href="/register" className="button-primary">Get started <ArrowRight size={16} /></Link>
        <a href="#learner-types" className="button-quiet">Compare learner types</a>
      </PageIntro>

      <section className="bg-white py-16 sm:py-24">
        <div className="mx-auto max-w-5xl px-6 sm:px-8 lg:px-10">
          <SectionHeader align="left" eyebrow="The journey" title="Registration to improvement," emphasis="step by step." />
          <ol className="relative mt-12 space-y-4 before:absolute before:bottom-6 before:left-[27px] before:top-6 before:w-px before:bg-[#ddd3f6] sm:before:left-[31px]">
            {steps.map(({ icon: Icon, title, time, text }, index) => <li key={title} className="relative grid grid-cols-[56px_1fr] gap-4 sm:grid-cols-[64px_1fr] sm:gap-6">
              <span className="relative z-10 flex h-14 w-14 items-center justify-center rounded-2xl border border-[#ddd3f6] bg-white text-[#5b3cc4] shadow-[0_0_0_6px_white] sm:h-16 sm:w-16"><Icon size={22} aria-hidden="true" /></span>
              <div className="rounded-2xl border border-[#e3e7ef] bg-[#fafbfd] p-5 sm:p-6">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1"><span className="font-mono text-[11px] text-[#8a93a5]">STEP {index + 1}</span><h3 className="text-lg font-semibold text-[#1b2232]">{title}</h3><span className="rounded-full bg-[#f1edfc] px-2.5 py-0.5 text-[11px] font-semibold text-[#46289f]">{time}</span></div>
                <p className="mt-2 text-sm leading-6 text-[#5b6578]">{text}</p>
              </div>
            </li>)}
          </ol>
        </div>
      </section>

      <section id="learner-types" className="scroll-mt-24 border-y border-[#e3e7ef] bg-[#f7f5fe] py-16 sm:py-24">
        <div className="mx-auto max-w-7xl px-6 sm:px-8 lg:px-10">
          <SectionHeader eyebrow="Learner types" title="Same platform," emphasis="different starting points." description="All three get the AI Mentor, assessments, resources, roadmaps and progress reports. What changes is what we ask and how we explain." />
          <div className="mt-10 overflow-x-auto rounded-2xl border border-[#e3e7ef] bg-white">
            <table className="w-full min-w-[720px] text-left text-sm">
              <caption className="sr-only">What differs between learner types</caption>
              <thead><tr className="border-b border-[#e3e7ef] bg-[#fafbfd]"><th scope="col" className="p-4 font-semibold text-[#5b6578]"> </th>{["College / university", "School student", "Independent learner"].map(h => <th key={h} scope="col" className="p-4 font-semibold text-[#1b2232]">{h}</th>)}</tr></thead>
              <tbody>{rows.map(([label, ...cells]) => <tr key={label} className="border-b border-[#eef0f5] last:border-0"><th scope="row" className="p-4 font-semibold text-[#344054]">{label}</th>{cells.map((cell, i) => <td key={i} className="p-4 leading-6 text-[#5b6578]">{cell}</td>)}</tr>)}</tbody>
            </table>
          </div>
        </div>
      </section>

      <section className="bg-white py-16 sm:py-20">
        <div className="mx-auto grid max-w-7xl gap-8 px-6 sm:px-8 md:grid-cols-3 lg:px-10">
          {[["What the AI Mentor sees", "Your profile, assessed skill levels, roadmap and (only with your consent) institution records. Not your bio, and never another learner’s data."],
            ["What staff can see", "Faculty see learners in their own departments; administrators act within granted permissions. Every view of learner data is audited."],
            ["When a person helps", "Ask for human support from your dashboard at any time, including for wellbeing concerns, and choose whether to attach your progress report."]]
            .map(([title, text]) => <article key={title}><h3 className="font-semibold text-[#1b2232]">{title}</h3><p className="mt-2 text-sm leading-6 text-[#5b6578]">{text}</p></article>)}
        </div>
      </section>

      <CtaBand title="Ten minutes from now," emphasis="you could have a plan." description="Sign up, pick your learner type and take one diagnostic. Your roadmap is ready straight after."
        primary={{ href: "/register", label: "Start now" }} secondary={{ href: "/resources", label: "Browse resources first" }} />
    </PublicLayout>
  );
}
