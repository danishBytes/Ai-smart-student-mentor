import type { Metadata } from "next";
import PublicLayout from "@/components/public/PublicLayout";

export const metadata: Metadata = {
  title: "Privacy Policy | Trialshopy",
  description: "What student information Trialshopy stores, who processes it, and the choices you have.",
};

// Plain-language description of what the software actually does. Keep it in step with
// SECURITY_AND_PRIVACY.md and DEPLOYMENT_SETTINGS.md (service providers) when either changes.
const sections: { title: string; body: (string | string[])[] }[] = [
  {
    title: "What we store",
    body: [[
      "Account: your name, email address, role and a protected (hashed) password, or your Google account identifier if you sign in with Google.",
      "Profile: learner category, age range, class or course, subjects, interests, goals, weekly learning time, preferred language, and portfolio items you add.",
      "Learning activity: assessment answers and scores, measured skill levels, your roadmap and the progress you record.",
      "AI Mentor conversations: the text of your questions and the answers. Trialshopy never receives or stores audio.",
      "Academic records (subjects, marks, attendance) and documents you upload, only if you or your institution provide them, and used in analysis only after you allow it.",
      "Consent decisions, support requests you create, and an access log (who opened what, without the content).",
    ]],
  },
  {
    title: "Why we use it",
    body: [
      "To run your account, measure skills, suggest careers and learning resources, build your roadmap, answer your AI Mentor questions and let you ask staff for help. We do not sell your data, show advertising, or use tracking or analytics cookies. Your sign-in session is kept in your browser's storage.",
    ],
  },
  {
    title: "The AI Mentor and outside AI services",
    body: [
      "Depending on how your institution set up Trialshopy, Mentor answers come either from an AI model on the institution's own server or from an outside AI service. The Mentor screen always names the service in use before you type.",
      "When an outside service is used, Trialshopy sends it your question, the recent messages in that conversation and a summary of your Trialshopy record (learner category, class or year, subjects and interests, target career, skill levels, assessment scores and roadmap). Marks and attendance are included only if you allowed academic records. Your name, email, phone number, uploaded documents and free-text profile fields are not sent.",
      [
        "Google Gemini API (free tier): Google's terms allow it to use free-tier content to improve its products, and its reviewers may read it. Google's terms also allow use only by people aged 18 or older, so Trialshopy does not send questions from anyone who has not confirmed they are 18 or older.",
        "Groq and Cloudflare Workers AI: both providers state that they do not use what is sent to train their models. Cloudflare states that it does not keep inputs or outputs after answering. Groq may keep them for up to 30 days to investigate abuse.",
      ],
      "AI answers can be wrong. The Mentor gives advice only: it makes no grading, admission or placement decisions and does not replace teachers or counsellors. Do not type passwords, phone numbers, addresses, health details or information about other people. You do not have to use the Mentor; the rest of Trialshopy works without it.",
    ],
  },
  {
    title: "Voice input",
    body: [
      "Voice input uses your browser's speech-to-text. Browsers such as Chrome and Edge send your speech to the browser maker's online service (for example Google or Microsoft). Trialshopy receives only the final text. Some read-aloud voices are online services too. You can always type instead. The camera is never used.",
    ],
  },
  {
    title: "Service providers that process data for us",
    body: [[
      "Supabase: database and uploaded-document storage (region: Singapore).",
      "Render: runs the Trialshopy server (region: Singapore).",
      "Vercel: delivers the website to your browser.",
      "Brevo: sends verification, password-reset and contact-form emails (it receives your email address and the message).",
      "The AI service named on the Mentor screen, if an outside one is used (see above).",
      "Google, only if you choose \"Sign in with Google\".",
    ]],
  },
  {
    title: "Who can see your information",
    body: [
      "You can see everything about yourself. Your Mentor conversations are visible only to you; no staff screen shows them. Staff see academic information only as group statistics with small groups hidden, plus a report you choose to attach to a support request. Faculty see support requests only from their own department. A share link or QR code shows a limited plan view and expires.",
    ],
  },
  {
    title: "Learners under 18",
    body: [
      "Learners under 18 need a parent or guardian to confirm consent by email before using the AI Mentor and sharing features. If the institution's outside AI service only allows adults, the Mentor is not available to learners under 18. All other features remain available.",
    ],
  },
  {
    title: "Your choices and rights",
    body: [[
      "Download all your data as a file: Profile → Download my data.",
      "Correct your profile at any time on the Profile page.",
      "Allow or withdraw use of academic records at any time on the Academics page. Withdrawing hides them everywhere, including from the Mentor.",
      "Delete your account and all your records: Profile → Delete my account. The access log keeps a record that a deletion happened, without your identity.",
      "Revoke any share link you created.",
    ]],
  },
  {
    title: "How long we keep it",
    body: [
      "Expired share links and sign-in codes stop working immediately and are removed in a regular clean-up. Everything else is kept until you delete your account or until the end of the retention period your institution sets. Deleting your account removes Trialshopy's copy only, not records held in your institution's own systems.",
    ],
  },
  {
    title: "Security",
    body: [
      "Connections use HTTPS. Passwords are hashed. Sign-in attempts are rate-limited. Uploaded documents are private and checked for integrity, and they can be downloaded only through your signed-in account. No system is perfectly secure. If we learn of a breach affecting you, your institution will tell you.",
    ],
  },
  {
    title: "Questions or complaints",
    body: [
      "Use the Contact page, or ask your institution's privacy contact.",
    ],
  },
];

export default function PrivacyPage() {
  return (
    <PublicLayout>
      <section className="mx-auto max-w-4xl px-6 py-24">
        <p className="text-sm font-bold uppercase tracking-widest text-[#5b3cc4]">LEGAL</p>
        <h1 className="mt-4 text-4xl font-extrabold text-slate-950">Privacy Policy</h1>
        <p className="mt-4 text-sm text-slate-500">Last updated 1 December 2026</p>
        <p className="mt-6 leading-8 text-slate-600">
          This page explains, in plain language, what information Trialshopy keeps about students, who
          processes it, and the choices you have.
        </p>
        <p className="mt-4 rounded-lg bg-amber-50 p-4 text-sm text-slate-700">
          This notice describes how the software works. Your institution must review and approve it, including
          the retention periods and privacy contact, before launch.
        </p>
        {sections.map(section => (
          <div key={section.title} className="mt-10">
            <h2 className="text-2xl font-bold text-slate-950">{section.title}</h2>
            {section.body.map((part, index) => Array.isArray(part)
              ? <ul key={index} className="mt-4 list-disc space-y-2 pl-6 leading-7 text-slate-600">{part.map(item => <li key={item}>{item}</li>)}</ul>
              : <p key={index} className="mt-4 leading-8 text-slate-600">{part}</p>)}
          </div>
        ))}
      </section>
    </PublicLayout>
  );
}
