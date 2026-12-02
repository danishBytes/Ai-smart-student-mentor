import type { Metadata } from "next";
import Link from "next/link";
import LegalPage, { type LegalSection } from "@/components/public/LegalPage";

export const metadata: Metadata = {
  title: "Terms of use | Trialshopy",
  description: "The basics of using Trialshopy: your account, fair use, and what AI guidance can and cannot do.",
};

// Plain-language summary of how the service works. Formal terms need the institution's legal review.
const sections: LegalSection[] = [
  { title: "Your account", body: ["Keep your password private and use your own account. Staff accounts are created by your institution and must not be shared. You can download or delete your data at any time from your profile."] },
  { title: "Using Trialshopy fairly", body: [[
    "Use the platform for learning, mentoring and supporting learners.",
    "Do not try to access other people’s information, upload harmful files, or overload the service.",
    "Only upload documents that belong to you and that you are allowed to share.",
  ]] },
  { title: "AI guidance", body: ["The AI mentor explains, suggests and teaches. It can be wrong, it does not make grading, admission or placement decisions, and it does not replace teachers or counsellors. For important decisions, ask for human support from your dashboard."] },
  { title: "Quizzes and reports", body: ["Trialshopy quizzes are practice checks, not certificates. Progress reports clearly separate what you reported, what staff confirmed and what you demonstrated."] },
  { title: "Privacy", body: ["How we handle your information is described in the privacy notice."] },
];

export default function TermsPage() {
  return <LegalPage eyebrow="Legal" title="Terms of use" sections={sections}
    intro="The basics of using Trialshopy: looking after your account, using the service fairly, and what AI guidance can and cannot do."
    footer={<p className="mt-10">Questions about these terms? <Link href="/contact">Contact us</Link> or read the <Link href="/privacy">privacy notice</Link>.</p>} />;
}
