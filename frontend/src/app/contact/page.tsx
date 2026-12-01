import type { Metadata } from "next";
import Link from "next/link";
import { Building2, Clock, HelpCircle, LifeBuoy, ShieldCheck, Wrench } from "lucide-react";
import PublicLayout from "@/components/public/PublicLayout";
import ContactForm from "@/components/public/ContactForm";
import { Eyebrow } from "@/components/public/sections";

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
  { q: "I am a teacher or administrator. How do I sign in?", a: "Staff accounts are created by your institution’s administrator and use a username, not an email. Use the Administration Login page." },
  { q: "My child is under 18. What do you need from me?", a: "Learners under 18 can send you a consent email. Until you confirm, the AI Mentor and sharing features stay off, while assessments and resources remain available." },
  { q: "How do I delete my account?", a: "Signed-in learners can download all their data or delete their account from the profile page at any time." },
];

export default function ContactPage() {
  return (
    <PublicLayout>
      <section className="hero-shell relative overflow-hidden">
        <div className="hero-grid absolute inset-0" aria-hidden="true" />
        <div className="relative mx-auto grid max-w-7xl gap-10 px-6 py-14 sm:px-8 sm:py-20 lg:grid-cols-[.85fr_1.15fr] lg:gap-14 lg:px-10">
          <div>
            <Eyebrow>Contact</Eyebrow>
            <h1 className="mt-6 text-[clamp(2.3rem,5vw,3.9rem)] font-[560] leading-[1.04] tracking-[-.055em] text-[#1b2232]">We read <span className="font-serif font-normal italic text-[#5b3cc4]">every message.</span></h1>
            <p className="mt-5 max-w-md leading-7 text-[#344054]">Send a message without signing in. It is stored securely and answered by email.</p>
            <p className="mt-4 flex items-center gap-2 text-sm text-[#5b6578]"><Clock size={16} aria-hidden="true" />Replies usually within two working days.</p>
            <ul className="mt-8 space-y-4">{topics.map(({ icon: Icon, title, text }) => <li key={title} className="flex gap-3"><span className="icon-chip shrink-0"><Icon size={17} aria-hidden="true" /></span><div><p className="text-sm font-semibold text-[#1b2232]">{title}</p><p className="text-sm leading-6 text-[#5b6578]">{text}</p></div></li>)}</ul>
          </div>
          <div><ContactForm /></div>
        </div>
      </section>

      <section className="bg-white py-14 sm:py-20">
        <div className="mx-auto max-w-4xl px-6 sm:px-8 lg:px-10">
          <Eyebrow>Before you write</Eyebrow>
          <h2 className="section-title mt-5 text-[clamp(1.9rem,3.6vw,2.8rem)]">Common <em>questions.</em></h2>
          <div className="mt-8 divide-y divide-[#e3e7ef] border-y border-[#e3e7ef]">{faqs.map(({ q, a }) => <details key={q} className="group py-4"><summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-semibold text-[#1b2232]">{q}<span aria-hidden="true" className="text-[#5b3cc4] transition group-open:rotate-45">+</span></summary><p className="mt-3 text-sm leading-6 text-[#5b6578]">{a}</p></details>)}</div>
          <p className="mt-8 text-sm text-[#5b6578]">Staff member? <Link href="/staff/login" className="font-semibold text-[#5b3cc4] underline">Administration Login</Link> · Learner? <Link href="/login" className="font-semibold text-[#5b3cc4] underline">Student sign-in</Link></p>
        </div>
      </section>
    </PublicLayout>
  );
}
