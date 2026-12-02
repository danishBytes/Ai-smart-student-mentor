import Link from "next/link";
import {
  ArrowRight, BookOpenCheck, BrainCircuit, Check, CircleCheck, ClipboardCheck, Compass, Eye, FileText, GraduationCap,
  Languages, Library, Lock, Map, School, ShieldCheck, Sparkles, UserRoundSearch,
} from "lucide-react";
import PublicLayout from "@/components/public/PublicLayout";
import { CtaBand, Eyebrow, NightBackdrop, SectionHeader } from "@/components/public/sections";

const challenges = [
  ["01", "Too much to weigh up", "Subjects, interests, goals and advice are hard to put together on your own."],
  ["02", "Learning without a thread", "Courses and videos help more when they connect to what you are working towards."],
  ["03", "A future still taking shape", "Choosing a career works better as a journey of discovery than a one-time decision."],
  ["04", "Progress that is hard to see", "Small wins deserve to be visible, especially while the bigger picture is forming."],
];

const steps = [
  { title: "Tell us about you", text: "College, school or learning on your own. Share your interests and goals, and skip anything that does not apply." },
  { title: "Find your level", text: "Take a short quiz. Every answer is explained, so you learn something even while you find your starting point." },
  { title: "Follow your plan", text: "Get clear steps ordered by what you need most and the time you have, each with a hand-picked resource." },
  { title: "Watch yourself grow", text: "Retake quizzes, tick off milestones and download a report that shows what has really changed." },
];

const audiences = [
  { icon: School, title: "School students", text: "A simple, safe start with class, subjects and interests. Friendly explanations, practice quizzes and a parent’s consent where it matters." },
  { icon: GraduationCap, title: "College & university", text: "Connect coursework to real skills and careers, get your details confirmed by staff, and prepare for internships and placements." },
  { icon: Sparkles, title: "Independent learners", text: "No forms about school or college. Pick the skills you want, find your level and follow a plan at your own pace." },
];

const principles = [
  { icon: UserRoundSearch, title: "Made around you", text: "Advice starts from your level, your goals and your language — not a one-size-fits-all script." },
  { icon: Eye, title: "Honest by design", text: "The mentor says when it is not sure, shows where an answer came from, and never makes up scores." },
  { icon: Lock, title: "You stay in control", text: "You choose what to share. Staff see only what their role allows, and every look at your data is recorded." },
  { icon: ShieldCheck, title: "Safe for younger learners", text: "Students under 18 need a parent or guardian’s go-ahead before the AI Mentor and sharing switch on." },
];

const ticker = ["AI mentor that teaches", "Short skill quizzes", "Personal roadmaps", "Career guidance", "Free learning resources", "Progress reports", "English · हिन्दी · Hinglish"];

function ProductPreview() {
  return <div className="mock-stage" aria-hidden="true">
    <div className="mock-float is-left"><span className="icon-chip !h-9 !w-9"><BrainCircuit size={17} /></span><span><b>Explained, step by step</b><small>Your mentor re-explains until it clicks</small></span></div>
    <div className="mock-float is-right"><span className="icon-chip !h-9 !w-9 !text-[var(--teal-700)]"><CircleCheck size={17} /></span><span><b>Milestone complete</b><small>SQL basics · 3 of 5 done</small></span></div>
    <div className="mock-window">
      <div className="mock-bar"><i /><i /><i /><span>trialshopy · your dashboard</span></div>
      <div className="mock-body">
        <div className="mock-side">
          <div className="mock-brand"><i />Trialshopy</div>
          {["Dashboard", "My roadmap", "Skill quizzes", "AI Mentor", "Careers", "Resources", "Progress report"].map((item, index) => <div key={item} className={`mock-nav ${index === 0 ? "is-active" : ""}`}><i />{item}</div>)}
        </div>
        <div className="mock-main">
          <div className="mock-hello"><small>Your learning space</small><p>Welcome back, Aanya.</p></div>
          <div className="mock-next"><div><small>Your next step</small><p>Practise SQL joins with two short exercises</p></div><b>Continue →</b></div>
          <div className="mock-card">
            <h4>Skills for Data Analyst</h4>
            {[["SQL", "72%", "4/5"], ["Python", "55%", "3/5"], ["Statistics", "38%", "2/5"], ["Excel", "84%", "4/5"]].map(([name, width, level]) => <div className="mock-skill" key={name}><span>{name}</span><em style={{ ["--w" as string]: width }} /><b>{level}</b></div>)}
          </div>
          <div className="mock-card">
            <h4>AI Mentor</h4>
            <div className="mock-chat"><p className="q">JOIN aur LEFT JOIN mein kya fark hai?</p><p className="a"><b>JOIN</b> sirf matching rows deta hai. <b>LEFT JOIN</b> left table ki saari rows rakhta hai…</p></div>
          </div>
          <div className="mock-card mock-hide-sm flex items-center gap-4"><span className="mock-ring" style={{ ["--p" as string]: 62 }} data-label="62%" /><div><h4 className="!mb-1">Roadmap progress</h4><p className="text-[11.5px] text-[var(--ink-500)]">5 of 8 milestones · review on 14 Jan</p></div></div>
          <div className="mock-card mock-hide-sm"><h4>This week</h4><div className="mock-steps"><span className="done"><i />SELECT and WHERE</span><span className="done"><i />GROUP BY</span><span className="now"><i />Joins</span><span><i />Subqueries</span></div></div>
        </div>
      </div>
    </div>
  </div>;
}

export default function HomePage() {
  return (
    <PublicLayout>
      <section className="mk-hero">
        <NightBackdrop />
        <div className="mk-container mk-hero-inner">
          <div className="animate-rise">
            <span className="mk-pill"><b><Sparkles size={12} aria-hidden="true" />New</b>Now answers in English, Hindi and Hinglish</span>
            <h1 className="mk-h1">Your potential, <span className="mk-em">with a plan.</span></h1>
            <p className="mk-lead">Trialshopy finds where you stand, builds a learning plan around you, and gives you a patient AI mentor for every question along the way.</p>
            <div className="mk-hero-actions">
              <Link href="/register" className="button-primary">Start learning free <ArrowRight size={16} aria-hidden="true" /></Link>
              <Link href="/how-it-works" className="button-ghost-light">See how it works</Link>
            </div>
            <div className="mk-trust"><span><Check size={15} aria-hidden="true" />Free for learners</span><span><Languages size={15} aria-hidden="true" />Three languages</span><span><ShieldCheck size={15} aria-hidden="true" />Private by design</span></div>
          </div>
          <ProductPreview />
        </div>
      </section>

      <div className="mk-ticker" aria-label="What Trialshopy includes">
        <div className="mk-ticker-track">{[...ticker, ...ticker].map((item, index) => <span key={index} aria-hidden={index >= ticker.length}><Sparkles size={14} aria-hidden="true" />{item}</span>)}</div>
      </div>

      <section className="mk-section">
        <div className="mk-container grid gap-12 lg:grid-cols-[.85fr_1.15fr] lg:gap-24">
          <div className="lg:sticky lg:top-28 lg:self-start">
            <Eyebrow>Why Trialshopy</Eyebrow>
            <h2 className="mk-h2 mt-5">The hardest part is knowing <em className="mk-em">where to begin.</em></h2>
            <p className="mk-lead mt-6">There is no shortage of information. What is missing is a clear picture of your own learning, useful guidance, and a next step that feels doable.</p>
            <Link href="/about" className="text-link mt-8">Why we built Trialshopy <ArrowRight size={15} aria-hidden="true" /></Link>
          </div>
          <div className="mk-rows">{challenges.map(([number, title, text]) => <article key={number} className="mk-row"><span className="mk-mono">{number}</span><h3 className="mk-h3">{title}</h3><p className="mk-body">{text}</p></article>)}</div>
        </div>
      </section>

      <section id="platform" className="mk-section is-tint scroll-mt-20">
        <div className="mk-container">
          <SectionHeader eyebrow="Inside the platform" title="Everything you need," emphasis="working as one." description="Six tools that share one picture of you, so every suggestion answers the same question: what is the most useful next step for you?" />
          <div className="bento">
            <Link href="/services#ai-mentor" className="bento-tile is-dark is-wide">
              <span className="mk-icon is-night"><BrainCircuit size={19} aria-hidden="true" /></span>
              <h3 className="mk-h3">An AI mentor that actually teaches</h3>
              <p>Explains ideas simply, walks through code line by line, and tries a different way when you say “I still don’t get it”.</p>
              <div className="bento-visual bento-chat" aria-hidden="true"><span className="q">Explain recursion like I&apos;m new to coding</span><span className="a">Imagine standing in a queue and asking the person ahead “what number are you?” Each person asks the next — until someone at the front just knows. That’s a <code>base case</code>.</span></div>
              <div className="bento-langs" aria-hidden="true"><span>English</span><span>हिन्दी</span><span>Hinglish</span><span>Voice input</span></div>
              <span className="bento-more">Meet your mentor <ArrowRight size={14} aria-hidden="true" /></span>
              <span className="bento-glow" aria-hidden="true" />
            </Link>
            <Link href="/services#assessments" className="bento-tile is-narrow">
              <span className="mk-icon"><ClipboardCheck size={19} aria-hidden="true" /></span>
              <h3 className="mk-h3">Quizzes that find your level</h3>
              <p>Short checks with every answer explained. Your results shape everything else.</p>
              <span className="bento-more">How quizzes work <ArrowRight size={14} aria-hidden="true" /></span>
            </Link>
            <Link href="/services#skill-gap-analysis" className="bento-tile is-third">
              <span className="mk-icon"><Compass size={19} aria-hidden="true" /></span>
              <h3 className="mk-h3">See the gap to your goal</h3>
              <p>Compare your skills with what a career needs.</p>
              <div className="bento-visual bento-bars" aria-hidden="true">{[["SQL", "70%", "80%"], ["Python", "52%", "80%"], ["Statistics", "36%", "60%"]].map(([name, have, need]) => <div key={name} className="bento-bar"><b className="font-medium">{name}</b><span style={{ ["--have" as string]: have, ["--need" as string]: need }} /></div>)}</div>
            </Link>
            <Link href="/services#personalised-roadmaps" className="bento-tile is-third">
              <span className="mk-icon"><Map size={19} aria-hidden="true" /></span>
              <h3 className="mk-h3">A plan made for you</h3>
              <p>Steps ordered by your biggest gaps and your free time.</p>
              <div className="bento-visual bento-steps" aria-hidden="true"><span className="bento-step is-done"><i>✓</i>Python basics</span><span className="bento-step is-now"><i>2</i>Functions & loops</span><span className="bento-step"><i>3</i>Mini project</span></div>
            </Link>
            <Link href="/resources" className="bento-tile is-third">
              <span className="mk-icon"><Library size={19} aria-hidden="true" /></span>
              <h3 className="mk-h3">Hand-picked resources</h3>
              <p>Trusted guides, open courses and practice sites — mostly free.</p>
              <div className="bento-visual bento-chips" aria-hidden="true">{["Python", "SQL", "Fractions", "Web basics", "Statistics", "Interviews", "Science"].map(chip => <span key={chip}>{chip}</span>)}</div>
            </Link>
            <Link href="/services#progress-reports" className="bento-tile is-half">
              <span className="mk-icon"><FileText size={19} aria-hidden="true" /></span>
              <h3 className="mk-h3">Progress you can show</h3>
              <p>Download a report, or share your plan with a QR code that expires on its own.</p>
              <div className="bento-visual bento-report" aria-hidden="true"><div><span>Quizzes completed</span><b className="text-[var(--ink-900)]">12</b></div><div><span>Skills improved</span><b className="text-[var(--teal-700)]">+4 levels</b></div></div>
            </Link>
            <Link href="/services#career-guidance" className="bento-tile is-half">
              <span className="mk-icon"><BookOpenCheck size={19} aria-hidden="true" /></span>
              <h3 className="mk-h3">Careers, explained</h3>
              <p>Explore roles, see the skills each one needs, and understand why a suggestion was made for you.</p>
              <span className="bento-more">Explore careers <ArrowRight size={14} aria-hidden="true" /></span>
            </Link>
          </div>
        </div>
      </section>

      <section id="how-it-works" className="mk-section scroll-mt-20">
        <div className="mk-container">
          <SectionHeader eyebrow="How it works" title="From a question to" emphasis="a way forward." description="About ten minutes to get started. After that, Trialshopy keeps adapting as you learn." />
          <div className="mk-steps">{steps.map((step, index) => <article key={step.title} className="mk-step"><span className="mk-step-num">0{index + 1}</span><h3 className="mk-h3">{step.title}</h3><p className="mk-body">{step.text}</p></article>)}</div>
        </div>
      </section>

      <section className="mk-section is-tint is-tight">
        <div className="mk-container">
          <SectionHeader eyebrow="Who it’s for" title="For every version of" emphasis="what’s next." description="Each kind of learner gets their own welcome and dashboard, with the same mentor, quizzes and plans underneath." />
          <div className="mt-12 grid gap-4 md:grid-cols-3">{audiences.map(({ icon: Icon, title, text }) => <article key={title} className="mk-card"><span className="mk-icon"><Icon size={19} aria-hidden="true" /></span><h3 className="mk-h3">{title}</h3><p className="mk-body">{text}</p></article>)}</div>
        </div>
      </section>

      <section className="mk-section is-night">
        <NightBackdrop />
        <div className="mk-container">
          <SectionHeader night eyebrow="Trust" title="Helpful AI." emphasis="Honest about its limits." description="AI is powerful and sometimes wrong. These promises keep it useful for learning and safe for learners." />
          <div className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{principles.map(({ icon: Icon, title, text }) => <article key={title} className="mk-card is-night"><span className="mk-icon is-night"><Icon size={19} aria-hidden="true" /></span><h3 className="mk-h3">{title}</h3><p className="mk-body">{text}</p></article>)}</div>
        </div>
      </section>

      <div className="h-20 bg-white sm:h-28" aria-hidden="true" />
      <CtaBand title="Make your next step" emphasis="your own." description="Create a free account, tell us a little about yourself, and see where to begin in about ten minutes."
        primary={{ href: "/register", label: "Create my free account" }} secondary={{ href: "/services", label: "Explore the platform" }} />
    </PublicLayout>
  );
}
