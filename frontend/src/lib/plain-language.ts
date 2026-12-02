// Friendly wording for guidance sentences produced by the recommendation and roadmap services.
// The API keeps its precise wording (tests and audits rely on it); learners see these versions.
// A rule that returns null hides a sentence that only describes internal scoring.
type Rule = [RegExp, string | null];

const RULES: Rule[] = [
  [/^Assess or reassess (.+?) to establish current evidence\.$/, 'Take a quiz on $1 to find your level.'],
  [/^Assess or reassess (.+?); unknown proficiency is not beginner proficiency\.$/, 'Take a quiz on $1 — until then we don’t know your level, so we won’t guess.'],
  [/^Practice (.+?) toward catalog level (\d+), then reassess\.$/, 'Practise $1 until you reach level $2, then retake the quiz.'],
  [/^Build projects using the demonstrated skills and refresh evidence as it expires\.$/, 'Build projects with the skills you’ve shown, and retake quizzes now and then to keep your results current.'],
  [/^Ask a career advisor to review this role while catalog requirements are completed\.$/, 'This career’s skill list is still being finished — a career advisor can help in the meantime.'],
  [/^Use your current education context \((.+)\) to discuss an appropriate study plan with an advisor; verify role-specific qualifications separately\.$/, 'Talk to an advisor about a study plan that fits your background ($1), and check any qualifications this role needs.'],
  [/^Add your education context to help plan study activities; it will not establish proficiency\.$/, 'Add your education background to help plan your studies.'],
  [/^No recognized explicit format preference; preference factor is neutral\.$/, null],
  [/^Weekly learning budget is unknown; effort in weeks is unavailable\.$/, 'Add how many hours a week you can study to see time estimates in weeks.'],
  [/^Set a positive weekly budget when ready to begin learning\.$/, 'Set how many hours a week you can study when you’re ready to begin.'],
  [/^(.+?): measured (\d)\/5, required (\d)\/5, gap \d+, importance [\d.]+\.$/, '$1: you’re at level $2 and your goal needs level $3.'],
  [/^Weighted gap points .*$/, null],
  [/^Estimated effort (\d+) minutes; weekly-budget factor .*$/, 'Takes about $1 minutes.'],
  [/^Explicit format preference factor .*$/, null],
  [/^Weeks assume the entire weekly budget .*$/, null],
  [/^Ordered by highest covered skill priority: .*$/, 'Placed here because it covers one of your most important gaps.'],
  [/^One highest-ranked resource per gap; .*$/, 'We picked the single best resource for each gap. Ticking it off records your learning; quizzes measure your skill.'],
  [/^Measured gap (\d+); importance [\d.]+\.$/, 'You’re $1 level(s) away from your goal on this skill.'],
  [/^No eligible recommendation is available \(.+\); no effort or completion is inferred\.$/, 'We don’t have a matching resource for this yet.'],
  [/^Current proficiency is unknown\. Take a supported assessment .*$/, 'We don’t know your level yet — take a quiz first so we can pick the right material.'],
  [/^Week numbers are a sequential remaining-effort estimate .*$/, 'Week numbers estimate when you’ll reach each step if you study your weekly hours.'],
  [/^Resource completion is self-reported learning activity, never measured skill mastery\.$/, 'Ticking off a resource records your learning; quizzes measure your skill.'],
];

/** The learner-facing version of one guidance sentence, or null when it should be hidden. */
export function plainSentence(text: string): string | null {
  for (const [pattern, replacement] of RULES) {
    if (pattern.test(text)) return replacement === null ? null : text.replace(pattern, replacement);
  }
  return text;
}

export function plainSentences(items: string[]): string[] {
  return items.map(plainSentence).filter((item): item is string => !!item);
}

/** Milestone titles: "Assess or reassess SQL" reads as "Take a quiz on SQL". */
export function plainTitle(title: string): string {
  return title.replace(/^Assess or reassess (.+)$/, 'Take a quiz on $1').replace(/^Learning roadmap: target needs review$/, 'Learning roadmap');
}

/** Learner-facing version of AI Mentor status and error messages. Set-up instructions meant for
 * administrators (environment settings, file paths) are replaced with a plain next step. */
export function friendlyMentorMessage(message: string): string {
  if (message.startsWith('The local AI model is loading (cold start)')) {
    return 'Your mentor is warming up (cold start). This can take a minute or two, and your first answer may be slow. Check again shortly.';
  }
  const cut = message.indexOf('Administrator:');
  if (cut === -1) return message;
  const lead = message.slice(0, cut).trim().replace(/ because .*$/, '.').replace(/\.\.$/, '.');
  return `${lead} Please try again later — everything else in Trialshopy still works, and you can ask a person for help from Human support.`;
}
