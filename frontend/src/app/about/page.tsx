import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, Eye, Flag, GraduationCap, HeartHandshake, Lock, Scale, School, Sparkles, UserRoundSearch } from "lucide-react";
import PublicLayout from "@/components/public/PublicLayout";
import { CtaBand, Eyebrow, PageIntro, SectionHeader } from "@/components/public/sections";

export const metadata: Metadata = {
  title: "About Trialshopy",
  description: "Why Trialshopy exists: personal, honest AI mentorship for college students, school students and independent learners.",
};

const gaps = [
  { stat: "Scattered", title: "Information without a thread", text: "Marks live in one place, courses in another, career advice somewhere else. Learners rarely see how the pieces connect." },
  { stat: "Generic", title: "Advice that ignores the learner", text: "The same guidance reaches a Class 8 student, a final-year engineer and a career changer, although their needs are very different." },
  { stat: "Unclear", title: "Progress that is hard to see", text: "Without evidence of what has improved, motivation fades and the next step feels arbitrary." },
];

const principles = [
  { icon: UserRoundSearch, title: "Learner first", text: "Every feature starts from one question: what is a useful next step for this person, at their level, in their language?" },
  { icon: Scale, title: "Evidence over assumptions", text: "Skill levels come from assessments, not from a degree name. What you tell us, what staff verify and what you demonstrate are always shown separately." },
  { icon: Eye, title: "Honest AI", text: "The AI Mentor explains and teaches, cites approved sources when it uses them, and says so when it does not know. It never invents scores or records." },
  { icon: Lock, title: "Privacy by design", text: "Learners control what is shared. Staff see only what their role allows, every access to learner data is audited, and minors need a guardian’s consent for sharing." },
];

const learners = [
  { icon: GraduationCap, title: "College and university students", text: "Connect coursework to skills and careers, have academic details verified by staff, and prepare for internships and placements." },
  { icon: School, title: "School students", text: "A simple, safe start: class, subjects and interests. Friendly explanations, practice quizzes and no pressure to pick a career." },
  { icon: Sparkles, title: "Independent learners", text: "No academic forms. Pick the skills you want, take a diagnostic, and get a roadmap whether you are upskilling or changing careers." },
];

export default function AboutPage() {
  return (
    <PublicLayout>
      <PageIntro eyebrow="About Trialshopy" title="Every learner deserves" highlight="a mentor who knows them."
        description="Trialshopy is an AI-powered learning and mentorship platform. It brings a learner’s goals, assessed skills and progress together, and turns them into guidance, practice and a plan they can follow.">
        <Link href="/register" className="button-primary">Start learning <ArrowRight size={16} /></Link>
        <Link href="/how-it-works" className="button-quiet">See how it works</Link>
      </PageIntro>

      <section className="bg-white py-16 sm:py-24">
        <div className="mx-auto max-w-7xl px-6 sm:px-8 lg:px-10">
          <SectionHeader eyebrow="The problem" title="Plenty of information." emphasis="Not enough direction."
            description="Learners are surrounded by courses, videos and advice. What is missing is a connected, personal view of where they stand and what to do next." />
          <div className="mt-10 grid gap-4 md:grid-cols-3">
            {gaps.map(gap => <article key={gap.title} className="rounded-2xl border border-[#e3e7ef] bg-[#fafbfd] p-6">
              <p className="font-mono text-[11px] uppercase tracking-[.16em] text-[#5b3cc4]">{gap.stat}</p>
              <h3 className="mt-4 text-lg font-semibold text-[#1b2232]">{gap.title}</h3>
              <p className="mt-2 text-sm leading-6 text-[#5b6578]">{gap.text}</p>
            </article>)}
          </div>
        </div>
      </section>

      <section className="border-y border-[#e3e7ef] bg-[#f7f5fe] py-16 sm:py-24">
        <div className="mx-auto grid max-w-7xl gap-6 px-6 sm:px-8 md:grid-cols-2 lg:px-10">
          <article className="rounded-3xl bg-[#1b1640] p-8 text-white sm:p-10">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-white/10"><Flag size={20} aria-hidden="true" /></span>
            <p className="mt-6 text-[11px] font-bold uppercase tracking-[.2em] text-violet-200">Our mission</p>
            <p className="mt-3 font-serif text-[clamp(1.6rem,2.6vw,2.2rem)] leading-snug">Make patient, personal guidance available to every learner, not only those who can afford a tutor or a counsellor.</p>
          </article>
          <article className="rounded-3xl border border-[#ddd3f6] bg-white p-8 sm:p-10">
            <span className="icon-chip"><HeartHandshake size={20} aria-hidden="true" /></span>
            <p className="mt-6 text-[11px] font-bold uppercase tracking-[.2em] text-[#5b3cc4]">Our vision</p>
            <p className="mt-3 font-serif text-[clamp(1.6rem,2.6vw,2.2rem)] leading-snug text-[#1b2232]">A learning companion that grows with you, from school, through college, into work and every new skill after that.</p>
          </article>
        </div>
      </section>

      <section className="bg-white py-16 sm:py-24">
        <div className="mx-auto grid max-w-7xl gap-12 px-6 sm:px-8 lg:grid-cols-[.8fr_1.2fr] lg:gap-20 lg:px-10">
          <div className="lg:sticky lg:top-32 lg:self-start"><Eyebrow>How we build</Eyebrow><h2 className="section-title mt-5 text-[clamp(2rem,4vw,3.2rem)]">Four principles <em>behind every feature.</em></h2>
            <p className="mt-5 max-w-md text-sm leading-7 text-[#5b6578]">AI is powerful and fallible. These rules keep it useful for learning and safe for learners.</p></div>
          <div className="grid gap-4 sm:grid-cols-2">
            {principles.map(({ icon: Icon, title, text }) => <article key={title} className="capability-card !min-h-0"><span className="capability-icon"><Icon size={18} aria-hidden="true" /></span>
              <h3 className="mt-6 text-lg font-semibold text-[#1b2232]">{title}</h3><p className="mt-2 text-sm leading-6 text-[#5b6578]">{text}</p></article>)}
          </div>
        </div>
      </section>

      <section className="bg-[#fafbfd] py-16 sm:py-24">
        <div className="mx-auto max-w-7xl px-6 sm:px-8 lg:px-10">
          <SectionHeader eyebrow="Who we serve" title="One platform," emphasis="three kinds of learners."
            description="Each learner type gets its own onboarding and dashboard, while sharing the same AI Mentor, assessments, resources and roadmaps." />
          <div className="mt-10 grid gap-4 md:grid-cols-3">
            {learners.map(({ icon: Icon, title, text }) => <article key={title} className="rounded-2xl border border-[#e3e7ef] bg-white p-6">
              <span className="icon-chip"><Icon size={19} aria-hidden="true" /></span>
              <h3 className="mt-5 font-semibold text-[#1b2232]">{title}</h3><p className="mt-2 text-sm leading-6 text-[#5b6578]">{text}</p></article>)}
          </div>
          <p className="mt-8 rounded-2xl border border-[#ddd3f6] bg-white p-5 text-sm leading-6 text-[#5b6578]">
            <strong className="text-[#1b2232]">What we do not claim.</strong> Trialshopy assessments are practice diagnostics, not certifications. Institution data appears only after it is imported or verified by authorised staff, and the AI Mentor can make mistakes, so important decisions deserve a human conversation too. You can ask for one from your dashboard.
          </p>
        </div>
      </section>

      <CtaBand title="Start with what you want" emphasis="to learn next." description="Create a free account, tell us a little about yourself, and take a short diagnostic to see where to begin."
        primary={{ href: "/register", label: "Create my account" }} secondary={{ href: "/services", label: "Explore the platform" }} />
    </PublicLayout>
  );
}
