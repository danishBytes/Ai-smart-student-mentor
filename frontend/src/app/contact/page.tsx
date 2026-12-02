import type { Metadata } from "next";
import Link from "next/link";
import { Building2, Clock, HelpCircle, LifeBuoy, ShieldCheck, Wrench } from "lucide-react";
import PublicLayout from "@/components/public/PublicLayout";
import ContactForm from "@/components/public/ContactForm";
import { Eyebrow, NightBackdrop } from "@/components/public/sections";

export const metadata: Metadata = {
  title: "Contact Trialshopy",
  description: "Questions about learning on Trialshopy, bringing it to your institution, privacy or technical problems.",
};

const topics = [
  { icon: HelpCircle, title: "Questions about Trialshopy", text: "How assessments, the AI Mentor or roadmaps work, and which learner type fits you." },
  { icon: LifeBuoy, title: "Help with your account", text: "Sign-in, email verification or profile issues. Signed-in learners can also ask for human support from their dashboard." },
  { icon: Building2, title: "Institutions", text: "Faculty portals, academic verification, campus kiosks and pilot programmes." },
  { icon: ShieldCheck, title: "Privacy and your data", text: "Access, correction or deletion requests, and questions about guardian consent." },
  { icon: Wrench, title: "Something is broken", text: "Tell us what you were doing and what you expected to happen." },
];

const faqs = [
  { q: "Is Trialshopy free for learners?", a: "Creating an account, assessments, the AI Mentor, roadmaps and progress reports are free for learners. Linked external resources are mostly free; any cost is stated on the resource." },
  { q: "I’m a teacher or administrator. How do I sign in?", a: "Staff accounts are created by your institution’s administrator and use a username, not an email. Use the Staff sign-in page." },
  { q: "How do I delete my account?", a: "Signed-in learners can download all their data or delete their account from the profile page at any time." },
];

export default function ContactPage() {
  return (
    <PublicLayout>
      <section className="mk-intro">
        <NightBackdrop />
        <div className="mk-container grid gap-12 pb-20 pt-[calc(68px+64px)] lg:grid-cols-[.85fr_1.15fr] lg:gap-16 lg:pb-28 lg:pt-[calc(68px+96px)]">
          <div className="animate-rise">
            <Eyebrow>Contact</Eyebrow>
            <h1 className="!text-[clamp(2.5rem,5vw,4rem)]">We read <span className="mk-em">every message.</span></h1>
            <p className="mk-lead">No account needed. Your message is stored securely and we reply by email.</p>
            <p className="mt-5 inline-flex items-center gap-2 rounded-full bg-white/5 px-3 py-1.5 text-sm text-white/70 ring-1 ring-white/10"><Clock size={15} aria-hidden="true" />Replies usually within two working days</p>
            <ul className="contact-topics">{topics.map(({ icon: Icon, title, text }) => <li key={title}><span className="mk-icon is-night"><Icon size={17} aria-hidden="true" /></span><div><strong>{title}</strong><p>{text}</p></div></li>)}</ul>
          </div>
          <div><ContactForm /></div>
        </div>
      </section>

      <section className="mk-section">
        <div className="mx-auto max-w-3xl px-5 sm:px-8">
          <Eyebrow>Before you write</Eyebrow>
          <h2 className="mk-h2 mt-5">Common <em className="mk-em">questions.</em></h2>
          <div className="mk-faq mt-10">{faqs.map(({ q, a }) => <details key={q}><summary>{q}<i aria-hidden="true">+</i></summary><p>{a}</p></details>)}</div>
          <p className="mt-10 text-sm text-[var(--ink-500)]">Staff member? <Link href="/staff/login" className="inline-link">Staff sign-in</Link> · Learner? <Link href="/login" className="inline-link">Student sign-in</Link></p>
        </div>
      </section>
    </PublicLayout>
  );
}
