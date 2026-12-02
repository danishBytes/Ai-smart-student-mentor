import type { Metadata } from "next";
import { ArrowRight, BookOpenCheck, Code2, Database, GraduationCap, Rocket, School } from "lucide-react";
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
      <PageIntro eyebrow="Learning hub" title="Hand-picked resources," highlight="sorted by what you want to learn."
        description="Trusted guides, open university courses and practice sites — mostly free. Once you sign in, we suggest the ones that match the skills you need next.">
        <a href="#browse" className="button-primary">Browse resources</a>
        <a href="#paths" className="button-ghost-light">See learning paths</a>
      </PageIntro>

      <section id="paths" className="mk-section is-tight scroll-mt-20">
        <div className="mk-container">
          <SectionHeader eyebrow="Learning paths" title="Not sure where to start?" emphasis="Follow a path." description="Suggested topic sequences. Your personal roadmap adapts these to your level and the time you have." />
          <ul className="mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">{paths.map(({ icon: Icon, title, audience, steps }) => <li key={title} className="path-card">
            <div className="flex items-center gap-3"><span className="mk-icon"><Icon size={18} aria-hidden="true" /></span><div><h3 className="mk-h3 !text-base">{title}</h3><p className="text-[13px] text-[var(--ink-500)]">{audience}</p></div></div>
            <ol className="path-steps">{steps.map((step, i) => <li key={step}><span>{i + 1}. {step}</span>{i < steps.length - 1 && <ArrowRight size={13} aria-hidden="true" className="text-[var(--ink-400)]" />}</li>)}</ol>
          </li>)}</ul>
        </div>
      </section>

      <ResourceHub />

      <CtaBand title="Get resources picked" emphasis="for your gaps." description="Take a short quiz and Trialshopy recommends what to study next, in order, with time estimates that fit your week."
        primary={{ href: "/register", label: "Create my account" }} secondary={{ href: "/login", label: "I already have an account" }} />
    </PublicLayout>
  );
}
