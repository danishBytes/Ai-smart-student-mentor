import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, BrainCircuit, ClipboardCheck, Eye, HandHeart, LineChart, ListChecks, Map, ShieldCheck, UserPlus, UsersRound } from "lucide-react";
import PublicLayout from "@/components/public/PublicLayout";
import { CtaBand, PageIntro, SectionHeader } from "@/components/public/sections";

export const metadata: Metadata = {
  title: "How Trialshopy works",
  description: "From sign-up to a personal roadmap: choose your learner type, build your profile, take a short quiz, learn with your AI mentor and track your progress.",
};

const steps = [
  { icon: UserPlus, title: "Create your account", time: "1 minute", text: "Sign up with your email or Google and confirm it. Staff accounts are created separately by your institution." },
  { icon: UsersRound, title: "Choose your learner type", time: "10 seconds", text: "College or university, school, or learning on your own. Your answer decides what we ask next, so nobody fills in forms that don’t apply." },
  { icon: ListChecks, title: "Build your profile", time: "2 minutes", text: "Interests, goals and preferred language, plus only the background that fits you. Save and finish later at any point." },
  { icon: ClipboardCheck, title: "Take a short quiz", time: "5 minutes", text: "Find your real starting point. Every answer comes with an explanation, and your results feed your plan." },
  { icon: Map, title: "Get your roadmap", time: "Instant", text: "Trialshopy orders steps by your biggest gaps and the hours you have, and attaches a checked resource to each one." },
  { icon: BrainCircuit, title: "Learn with your AI mentor", time: "Any time", text: "Ask questions, paste code, or say “explain it more simply”. Your mentor knows your level and plan, and can reply in Hinglish." },
  { icon: LineChart, title: "Track and improve", time: "Weekly", text: "Tick off progress, retake quizzes, and download a report that separates what you said, what staff confirmed and what you showed." },
];

const rows: [string, string, string, string][] = [
  ["Academic details", "Institution, course, year, enrolment number", "Class and subjects only", "None required"],
  ["Verification", "Staff can confirm your institution and documents", "Not needed", "Not needed"],
  ["Getting started", "Quizzes linked to your course", "Age-appropriate maths, science and coding quizzes", "Quizzes for the skills you choose"],
  ["Career guidance", "Role comparison and skill gaps", "Optional exploration, no pressure to choose", "Career-change and upskilling paths"],
  ["Safety", "Standard privacy controls", "Parent or guardian consent for the AI mentor and sharing", "Standard privacy controls"],
];

const promises = [
  { icon: Eye, title: "What the AI mentor sees", text: "Your profile, skill levels, plan and — only if you allow it — your institution’s records. Never another learner’s data." },
  { icon: ShieldCheck, title: "What staff can see", text: "Faculty see learners in their own departments; administrators work within the access they are given. Every view is recorded." },
  { icon: HandHeart, title: "When a person helps", text: "Ask for human support from your dashboard at any time, including for wellbeing, and choose whether to attach your progress report." },
];

export default function HowItWorksPage() {
  return (
    <PublicLayout>
      <PageIntro eyebrow="How it works" title="From your first question" highlight="to visible progress."
        description="Seven steps and about ten minutes to get started. After that, Trialshopy keeps adapting as you learn.">
        <Link href="/register" className="button-primary">Get started <ArrowRight size={16} aria-hidden="true" /></Link>
        <a href="#learner-types" className="button-ghost-light">Compare learner types</a>
      </PageIntro>

      <section className="mk-section">
        <div className="mx-auto max-w-4xl px-5 sm:px-8">
          <SectionHeader align="left" eyebrow="The journey" title="Sign-up to improvement," emphasis="step by step." />
          <ol className="mk-timeline">
            {steps.map(({ icon: Icon, title, time, text }, index) => <li key={title} className="mk-tl-item">
              <span className="mk-tl-icon"><Icon size={22} aria-hidden="true" /></span>
              <div className="mk-tl-body">
                <div className="mk-tl-meta"><span className="mk-mono">STEP {index + 1}</span><h3 className="mk-h3">{title}</h3><span className="mk-badge">{time}</span></div>
                <p className="mk-body mt-2">{text}</p>
              </div>
            </li>)}
          </ol>
        </div>
      </section>

      <section id="learner-types" className="mk-section is-tint scroll-mt-20">
        <div className="mk-container">
          <SectionHeader eyebrow="Learner types" title="Same platform," emphasis="different starting points." description="Everyone gets the AI mentor, quizzes, resources, roadmaps and progress reports. What changes is what we ask and how we explain." />
          <div className="mk-table-wrap mt-12">
            <table className="mk-table">
              <caption className="sr-only">What differs between learner types</caption>
              <thead><tr><th scope="col"><span className="sr-only">Topic</span></th>{["College / university", "School student", "Independent learner"].map(h => <th key={h} scope="col">{h}</th>)}</tr></thead>
              <tbody>{rows.map(([label, ...cells]) => <tr key={label}><th scope="row">{label}</th>{cells.map((cell, i) => <td key={i}>{cell}</td>)}</tr>)}</tbody>
            </table>
          </div>
        </div>
      </section>

      <section className="mk-section is-tight">
        <div className="mk-container grid gap-4 md:grid-cols-3">
          {promises.map(({ icon: Icon, title, text }) => <article key={title} className="mk-card"><span className="mk-icon"><Icon size={19} aria-hidden="true" /></span><h3 className="mk-h3">{title}</h3><p className="mk-body">{text}</p></article>)}
        </div>
      </section>

      <CtaBand title="Ten minutes from now," emphasis="you could have a plan." description="Sign up, pick your learner type and take one quiz. Your roadmap is ready straight after."
        primary={{ href: "/register", label: "Start now" }} secondary={{ href: "/resources", label: "Browse resources first" }} />
    </PublicLayout>
  );
}
