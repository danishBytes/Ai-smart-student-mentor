import type { Metadata } from "next";
import { BookOpenCheck, Code2, Database, GraduationCap, Rocket, School } from "lucide-react";
import PublicLayout from "@/components/public/PublicLayout";
import ResourceHub from "@/components/public/ResourceHub";
import { CtaBand, PageIntro, SectionHeader } from "@/components/public/sections";

export const metadata: Metadata = {
  title: "Learning resources",
  description: "Search checked, mostly free learning resources in programming, web development, data, AI, maths, science, communication and careers.",
};

const paths = [
  { icon: Code2, title: "Start programming", audience: "Beginners of any age", steps: ["Programming fundamentals", "Python", "Problem solving"] },
  { icon: Rocket, title: "Become a web developer", audience: "College and self learners", steps: ["HTML and CSS", "JavaScript", "React and Next.js"] },
  { icon: Database, title: "Work with data", audience: "College and self learners", steps: ["SQL and databases", "Python", "Statistics"] },
  { icon: BookOpenCheck, title: "Understand AI", audience: "Anyone curious", steps: ["What AI is (and is not)", "Machine learning", "Linear algebra intuition"] },
  { icon: School, title: "School foundations", audience: "Classes 6 to 10", steps: ["Mathematics", "Science", "Coding with blocks"] },
  { icon: GraduationCap, title: "Get career-ready", audience: "Final-year and job seekers", steps: ["Communication", "Resume and portfolio", "Interview practice"] },
];

export default function ResourcesPage() {
  return (
    <PublicLayout>
      <PageIntro eyebrow="Learning hub" title="Checked resources," highlight="organised by what you want to learn."
        description="Official documentation, open university courses and practice sites, mostly free. Signed-in learners get them recommended against their own skill gaps.">
        <a href="#browse" className="button-primary">Browse resources</a>
        <a href="#paths" className="button-quiet">See learning paths</a>
      </PageIntro>

      <section id="paths" className="scroll-mt-24 bg-white pt-14 sm:pt-20">
        <div className="mx-auto max-w-7xl px-6 sm:px-8 lg:px-10">
          <SectionHeader eyebrow="Learning paths" title="Not sure where to start?" emphasis="Follow a path." description="Suggested sequences of topics. Your personal roadmap adapts these to your assessed level and available time." />
          <ul className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{paths.map(({ icon: Icon, title, audience, steps }) => <li key={title} className="rounded-2xl border border-[#e3e7ef] bg-[#fafbfd] p-5">
            <div className="flex items-center gap-3"><span className="icon-chip"><Icon size={18} aria-hidden="true" /></span><div><h3 className="font-semibold text-[#1b2232]">{title}</h3><p className="text-xs text-[#5b6578]">{audience}</p></div></div>
            <ol className="mt-4 flex flex-wrap items-center gap-1.5 text-xs font-medium text-[#344054]">{steps.map((step, i) => <li key={step} className="flex items-center gap-1.5"><span className="rounded-full border border-[#ddd3f6] bg-white px-2.5 py-1">{i + 1}. {step}</span>{i < steps.length - 1 && <span aria-hidden="true" className="text-[#8a93a5]">→</span>}</li>)}</ol>
          </li>)}</ul>
        </div>
      </section>

      <ResourceHub />

      <CtaBand title="Get resources picked" emphasis="for your gaps." description="Take a diagnostic and Trialshopy recommends what to study next, in order, with time estimates that fit your week."
        primary={{ href: "/register", label: "Create my account" }} secondary={{ href: "/login", label: "I already have an account" }} />
    </PublicLayout>
  );
}
