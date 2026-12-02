import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, Eye, Flag, GraduationCap, HeartHandshake, Info, Lock, Scale, School, Sparkles, UserRoundSearch } from "lucide-react";
import PublicLayout from "@/components/public/PublicLayout";
import { CtaBand, Eyebrow, PageIntro, SectionHeader } from "@/components/public/sections";

export const metadata: Metadata = {
  title: "About Trialshopy",
  description: "Why Trialshopy exists: personal, honest AI mentorship for college students, school students and independent learners.",
};

const gaps = [
  { stat: "Scattered", title: "Information without a thread", text: "Marks live in one place, courses in another, career advice somewhere else. It is hard to see how the pieces connect." },
  { stat: "Generic", title: "Advice that ignores the learner", text: "The same tips reach a Class 8 student, a final-year engineer and a career changer, even though their needs are very different." },
  { stat: "Invisible", title: "Progress that is hard to see", text: "Without proof of what has improved, motivation fades and the next step feels random." },
];

const principles = [
  { icon: UserRoundSearch, title: "Learner first", text: "Every feature starts from one question: what is a useful next step for this person, at their level, in their language?" },
  { icon: Scale, title: "Proof over guesses", text: "Skill levels come from quizzes and reviewed work, not from a degree name. What you tell us, what staff confirm and what you show are always kept separate." },
  { icon: Eye, title: "Honest AI", text: "The mentor explains and teaches, shows its sources when it uses them, and says so when it does not know. It never invents scores or records." },
  { icon: Lock, title: "Privacy by design", text: "You control what is shared. Staff see only what their role allows, every look at your data is recorded, and under-18s need a parent’s consent to share." },
];

const learners = [
  { icon: GraduationCap, title: "College and university students", text: "Connect coursework to skills and careers, have your academic details confirmed by staff, and prepare for internships and placements." },
  { icon: School, title: "School students", text: "A simple, safe start: class, subjects and interests. Friendly explanations, practice quizzes and no pressure to pick a career." },
  { icon: Sparkles, title: "Independent learners", text: "No school forms. Pick the skills you want, find your level, and get a plan whether you are upskilling or changing careers." },
];

export default function AboutPage() {
  return (
    <PublicLayout>
      <PageIntro eyebrow="About Trialshopy" title="Every learner deserves" highlight="a mentor who knows them."
        description="Trialshopy brings your goals, skills and progress together and turns them into guidance, practice and a plan you can actually follow.">
        <Link href="/register" className="button-primary">Start learning <ArrowRight size={16} aria-hidden="true" /></Link>
        <Link href="/how-it-works" className="button-ghost-light">See how it works</Link>
      </PageIntro>

      <section className="mk-section">
        <div className="mk-container">
          <SectionHeader eyebrow="The problem" title="Plenty of information." emphasis="Not enough direction."
            description="Learners are surrounded by courses, videos and advice. What is missing is a clear, personal view of where they stand and what to do next." />
          <div className="mt-12 grid gap-4 md:grid-cols-3">
            {gaps.map(gap => <article key={gap.title} className="mk-card">
              <span className="mk-badge">{gap.stat}</span>
              <h3 className="mk-h3">{gap.title}</h3>
              <p className="mk-body">{gap.text}</p>
            </article>)}
          </div>
        </div>
      </section>

      <section className="mk-section is-tint is-tight">
        <div className="mk-container grid gap-4 md:grid-cols-2">
          <article className="mk-card is-feature !p-8 sm:!p-10">
            <span className="mk-icon is-night"><Flag size={19} aria-hidden="true" /></span>
            <p className="mk-eyebrow mt-8"><span aria-hidden="true" />Our mission</p>
            <p className="mk-quote mt-4">Make patient, personal guidance available to every learner — not only those who can afford a tutor or counsellor.</p>
          </article>
          <article className="mk-card !p-8 sm:!p-10">
            <span className="mk-icon"><HeartHandshake size={19} aria-hidden="true" /></span>
            <p className="mk-eyebrow mt-8"><span aria-hidden="true" />Our vision</p>
            <p className="mk-quote mt-4 text-[var(--ink-900)]">A learning companion that grows with you — from school, through college, into work and every new skill after that.</p>
          </article>
        </div>
      </section>

      <section className="mk-section">
        <div className="mk-container grid gap-12 lg:grid-cols-[.8fr_1.2fr] lg:gap-20">
          <div className="lg:sticky lg:top-28 lg:self-start"><Eyebrow>How we build</Eyebrow><h2 className="mk-h2 mt-5">Four principles <em className="mk-em">behind every feature.</em></h2>
            <p className="mk-lead mt-6">AI is powerful and sometimes wrong. These rules keep it useful for learning and safe for learners.</p></div>
          <div className="grid gap-4 sm:grid-cols-2">
            {principles.map(({ icon: Icon, title, text }) => <article key={title} className="mk-card is-hover"><span className="mk-icon"><Icon size={19} aria-hidden="true" /></span>
              <h3 className="mk-h3">{title}</h3><p className="mk-body">{text}</p></article>)}
          </div>
        </div>
      </section>

      <section className="mk-section is-tint">
        <div className="mk-container">
          <SectionHeader eyebrow="Who we serve" title="One platform," emphasis="three kinds of learners."
            description="Each learner gets their own welcome and dashboard, while sharing the same AI mentor, quizzes, resources and plans." />
          <div className="mt-12 grid gap-4 md:grid-cols-3">
            {learners.map(({ icon: Icon, title, text }) => <article key={title} className="mk-card">
              <span className="mk-icon"><Icon size={19} aria-hidden="true" /></span>
              <h3 className="mk-h3">{title}</h3><p className="mk-body">{text}</p></article>)}
          </div>
          <div className="mk-note mt-8"><Info size={18} className="mt-1 shrink-0 text-[var(--brand-600)]" aria-hidden="true" /><p>
            <strong>What we don’t claim.</strong> Trialshopy quizzes are practice checks, not certificates. School or college records appear only after your institution shares them or staff confirm them. The AI mentor can make mistakes, so big decisions deserve a human conversation too — you can ask for one from your dashboard.
          </p></div>
        </div>
      </section>

      <div className="h-20 bg-white sm:h-28" aria-hidden="true" />
      <CtaBand title="Start with what you want" emphasis="to learn next." description="Create a free account, tell us a little about yourself, and take a short quiz to see where to begin."
        primary={{ href: "/register", label: "Create my account" }} secondary={{ href: "/services", label: "Explore the platform" }} />
    </PublicLayout>
  );
}
