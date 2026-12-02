import type { Metadata } from "next";
import Link from "next/link";
import { ArrowRight, BrainCircuit, Building2, ChartNoAxesCombined, Check, ClipboardCheck, Compass, FileText, Library, Map, MonitorSmartphone, QrCode, ShieldCheck, Users } from "lucide-react";
import PublicLayout from "@/components/public/PublicLayout";
import { CtaBand, Eyebrow, NightBackdrop, PageIntro, SectionHeader } from "@/components/public/sections";

export const metadata: Metadata = {
  title: "The Trialshopy platform",
  description: "AI mentor, skill quizzes, skill gap analysis, career guidance, personal roadmaps, learning resources, progress reports and tools for institutions.",
};

const features = [
  { icon: BrainCircuit, name: "AI Mentor", tagline: "A tutor that adapts to you", points: ["Explains ideas simply, with everyday examples and step-by-step code walkthroughs", "Tries a different explanation when you are stuck, then checks with a practice question", "Replies in English, Hindi or Hinglish — type or speak, and listen to answers", "Knows your level and plan, and shows where an answer came from"] },
  { icon: ClipboardCheck, name: "Assessments", tagline: "Find out where you stand", points: ["Quizzes for programming, web, data, AI, maths, science, communication and careers", "Beginner and intermediate levels — save and come back any time", "Instant scores with an explanation for every answer", "Retake whenever you like to see how far you have come"] },
  { icon: ChartNoAxesCombined, name: "Skill gap analysis", tagline: "Facts, not guesses", points: ["Compares your quiz results with what your chosen career needs", "Skills you have not tried yet are shown as unknown, never as zero", "Scores are calculated by fixed rules — AI only explains them", "Tells you why each skill needs attention"] },
  { icon: Compass, name: "Career guidance", tagline: "Explore before you commit", points: ["Career profiles with the skills each one needs", "Compare roles side by side against your own results", "Younger learners can explore interests without choosing a career", "Every suggestion explains its reasoning"] },
  { icon: Map, name: "Personalised roadmaps", tagline: "A plan you can follow", points: ["Steps ordered by your biggest gaps and the hours you have each week", "Linked resources and check-in quizzes along the way", "Track progress and set a date to review your plan", "Updated plans keep your earlier versions"] },
  { icon: Library, name: "Learning resources", tagline: "Hand-picked, free first", points: ["Trusted guides, open courses and practice sites", "Search and filter by topic, level and format", "Suggestions matched to the skills you need next", "Links are checked and any cost is stated clearly"] },
  { icon: FileText, name: "Progress reports", tagline: "Proof of progress", points: ["A downloadable report of quizzes, skills, milestones and activity", "What you said, what staff confirmed and what you showed are kept apart", "Open your plan on a phone with a QR link that expires and can be switched off", "Download or delete your data whenever you want"] },
];

const institution = [
  { icon: ShieldCheck, title: "Academic verification", text: "Learners upload marksheets or ID cards; faculty and administrators approve or decline them with a reason. Students can never verify themselves." },
  { icon: Users, title: "Faculty portal", text: "Faculty see only learners in their own departments, review submitted work, and answer requests for one-to-one help." },
  { icon: Building2, title: "Administration", text: "A lead administrator creates staff accounts with exactly the access each person needs. Every sensitive action is recorded." },
  { icon: MonitorSmartphone, title: "Campus kiosk", text: "A touch-friendly kiosk for shared screens on campus, with automatic sign-out, privacy prompts and health monitoring." },
];

const slug = (name: string) => name.toLowerCase().replace(/\s+/g, "-");

export default function ServicesPage() {
  return (
    <PublicLayout>
      <PageIntro eyebrow="The platform" title="Everything you need to learn," highlight="in one place."
        description="Seven tools that share one understanding of you: what you want, what you have shown you can do, and what to do next."
        aside={<div className="mk-intro-aside">{features.slice(0, 4).map(({ icon: Icon, name, tagline }) => <a key={name} href={`#${slug(name)}`} className="mk-glass"><span className="mk-icon is-night"><Icon size={18} aria-hidden="true" /></span><p>{name}</p><small>{tagline}</small></a>)}</div>}>
        <Link href="/register" className="button-primary">Try it free <ArrowRight size={16} aria-hidden="true" /></Link>
        <a href="#for-institutions" className="button-ghost-light">For institutions</a>
      </PageIntro>

      <section className="mk-section">
        <div className="mk-container">
          <SectionHeader eyebrow="For learners" title="Seven tools." emphasis="One learner profile." description="Each tool feeds the others: quizzes sharpen your plan, your plan shapes your mentor’s advice, and your report shows the result." />
          <div className="mt-14">
            {features.map(({ icon: Icon, name, tagline, points }, index) => <article id={slug(name)} key={name} className="mk-feature">
              <div className="mk-feature-head"><span className="mk-icon"><Icon size={19} aria-hidden="true" /></span><div><span className="mk-mono">0{index + 1} / 07</span><h3 className="mt-1">{name}</h3><p>{tagline}</p></div></div>
              <ul className="mk-checks">{points.map(point => <li key={point}><Check size={16} aria-hidden="true" />{point}</li>)}</ul>
            </article>)}
          </div>
        </div>
      </section>

      <section id="for-institutions" className="mk-section is-night scroll-mt-20">
        <NightBackdrop />
        <div className="mk-container">
          <SectionHeader night eyebrow="For institutions" title="Support at scale," emphasis="with clear boundaries." description="Colleges and universities can add verification, faculty mentoring and campus kiosks. Academic records are added through a checked upload from your existing systems." />
          <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {institution.map(({ icon: Icon, title, text }) => <article key={title} className="mk-card is-night"><span className="mk-icon is-night"><Icon size={18} aria-hidden="true" /></span><h3 className="mk-h3">{title}</h3><p className="mk-body">{text}</p></article>)}
          </div>
          <div className="mt-10 flex flex-wrap gap-3"><Link href="/contact" className="button-light">Talk to us about a pilot <ArrowRight size={16} aria-hidden="true" /></Link><Link href="/staff/login" className="button-ghost-light">Staff sign-in</Link></div>
        </div>
      </section>

      <section className="mk-section is-tight">
        <div className="mk-container flex flex-col items-start justify-between gap-6 md:flex-row md:items-center">
          <div className="flex items-start gap-4"><span className="mk-icon"><QrCode size={18} aria-hidden="true" /></span><div><Eyebrow>Privacy</Eyebrow><h2 className="mk-h3 mt-3 !text-xl">Your data stays yours</h2><p className="mk-body mt-1 max-w-2xl">Share links expire and can be switched off, staff access is limited and recorded, and you can download or delete your account from your profile.</p></div></div>
          <Link href="/privacy" className="text-link shrink-0">Read the privacy notice <ArrowRight size={15} aria-hidden="true" /></Link>
        </div>
      </section>

      <CtaBand title="See the platform" emphasis="from the inside." description="Create a free learner account. It takes about two minutes, and you can skip anything that does not apply to you."
        primary={{ href: "/register", label: "Create my account" }} secondary={{ href: "/how-it-works", label: "How it works" }} />
    </PublicLayout>
  );
}
