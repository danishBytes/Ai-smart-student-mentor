/** Mirrors the backend staff password policy (staff_account_service.password_problems) for instant feedback. */
export function passwordProblems(password: string, username = "", fullName = "") {
  const problems: string[] = [];
  if (password.length < 12) problems.push("at least 12 characters");
  const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter(pattern => pattern.test(password)).length;
  if (classes < 3) problems.push("three of: lowercase, uppercase, digit, symbol");
  const lowered = password.toLowerCase();
  if ([username, ...fullName.toLowerCase().split(/\s+/)].some(word => word && word.length >= 3 && lowered.includes(word.toLowerCase()))) problems.push("not your username or name");
  return problems;
}

export const PERMISSION_LABELS: Record<string, string> = {
  'learners.manage': 'Learner accounts',
  'academic.verify': 'Academic verification',
  'academic.import': 'Academic record import',
  'content.manage': 'Content catalogs',
  'institution.manage': 'Institution & kiosks',
  'faculty.provision': 'Faculty accounts',
  'support.manage': 'Support & contact',
  'audit.view': 'Audit log',
};
