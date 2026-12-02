"use client";
import { useEffect, useState, type ReactNode } from 'react';
import { AlertTriangle, Inbox } from 'lucide-react';
import { errorMessage, safeUrl } from '@/lib/student-api';
import { plainSentences } from '@/lib/plain-language';

export const buttonClass = 'student-button';
export const secondaryButtonClass = 'button-secondary';
export const inputClass = 'student-input';
const studentLabels: Record<string, string> = { no_assessment_evidence: 'Not assessed yet', insufficient_evidence: 'Take another assessment', requirement_met: 'Target reached', skill_gap: 'Ready to improve', total_skills: 'Skills for your goal', missing_profile: 'Complete your profile', missing_target_role: 'Choose your career goal', no_assessment_records: 'Take your first assessment', self_reported: 'Added by you' };
export const label = (value: string) => studentLabels[value] ?? value.replaceAll('_', ' ');

/** Badge colour for a status value, so the same status looks the same on every page. */
export function tone(status: string | null | undefined): 'success' | 'warning' | 'danger' | 'neutral' | undefined {
  const value = (status ?? '').toLowerCase();
  if (['strength', 'requirement_met', 'completed', 'closed', 'active', 'ok', 'online', 'ready', 'granted', 'comparable', 'verified', 'confirmed'].includes(value)) return 'success';
  if (['needs_attention', 'skill_gap', 'low', 'stale', 'open', 'expired', 'in_review', 'pending', 'new', 'in_progress'].includes(value)) return 'warning';
  if (['offline', 'revoked', 'failed', 'rejected', 'deactivated'].includes(value)) return 'danger';
  if (['no_assessment_evidence', 'insufficient_evidence', 'no_records', 'not_started', 'no_assessment_records', 'never_seen', 'not_submitted', 'not_required', 'self_reported'].includes(value)) return 'neutral';
  return undefined;
}
export function Badge({ status, children }: { status?: string | null; children?: ReactNode }) {
  return <span className="status-badge" data-tone={tone(status)}>{children ?? label(status ?? '')}</span>;
}
export function Card({ title, children, id, description, actions, icon }: { title: string; children: ReactNode; id?: string; description?: ReactNode; actions?: ReactNode; icon?: ReactNode }) {
  return <section id={id} className="student-card space-y-4" aria-labelledby={id ? id + '-title' : undefined}>
    <div className="flex flex-wrap items-start justify-between gap-3"><div className="flex min-w-0 items-start gap-3">{icon && <span className="empty-icon !m-0 shrink-0" aria-hidden="true">{icon}</span>}<div className="min-w-0 space-y-1"><h2 id={id ? id + '-title' : undefined} className="text-lg font-semibold tracking-tight">{title}</h2>{description && <p className="card-description">{description}</p>}</div></div>{actions && <div className="flex flex-wrap gap-2">{actions}</div>}</div>
    {children}
  </section>;
}
export function Heading({ children, description, kicker = 'Your learning space', actions }: { children: ReactNode; description?: string; kicker?: string; actions?: ReactNode }) {
  const heading = <div className="student-heading"><p className="student-kicker">{kicker}</p><h1>{children}</h1>{description && <p>{description}</p>}</div>;
  return actions ? <div className="page-head">{heading}<div className="page-actions">{actions}</div></div> : heading;
}
export function Empty({ children, icon }: { children: ReactNode; icon?: ReactNode }) {
  return <div className="student-empty"><span className="empty-icon" aria-hidden="true">{icon ?? <Inbox size={18} />}</span>{children}</div>;
}
export function Loading({ text = 'Loading your learning data…' }: { text?: string }) {
  return <div role="status" className="student-loading"><span><span className="student-spinner" />{text}</span><span className="skeleton mt-3" style={{ width: '70%' }} aria-hidden="true" /><span className="skeleton mt-2" style={{ width: '45%' }} aria-hidden="true" /></div>;
}
export function Failure({ error, retry }: { error: unknown; retry?: () => void }) {
  return <div role="alert" className="failure"><AlertTriangle size={18} aria-hidden="true" /><div className="space-y-3"><p>{errorMessage(error)}</p>{retry && <button className="button-secondary" onClick={retry}>Try again</button>}</div></div>;
}
export function Lines({ items }: { items: string[] }) { return <ul className="space-y-1.5 text-sm text-[var(--ink-600)]">{plainSentences(items).map((text, i) => <li key={i} className="flex gap-2"><span aria-hidden="true" className="mt-[9px] h-1 w-1 shrink-0 rounded-full bg-[var(--brand-400)]" />{text}</li>)}</ul>; }
export function ExternalLink({ url, children }: { url: string; children: ReactNode }) {
  const href = safeUrl(url);
  return href ? <a className="font-semibold text-[var(--brand-700)] underline decoration-[var(--brand-200)] underline-offset-[3px] hover:decoration-current" href={href} target="_blank" rel="noopener noreferrer">{children} <span aria-hidden="true">↗</span><span className="sr-only">(opens in a new tab)</span></a> : <span>{children} (link not available)</span>;
}
export function useQuery<T>(load: () => Promise<T>) {
  const [state, setState] = useState<{ data?: T; error?: unknown; loading: boolean }>({ loading: true });
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    let current = true;
    Promise.resolve().then(() => { if (current) setState({ loading: true }); }).then(load).then(
      data => { if (current) setState({ data, loading: false }); },
      error => { if (current) setState({ error, loading: false }); },
    );
    return () => { current = false; };
  }, [load, revision]);
  return { ...state, reload: () => setRevision(n => n + 1) };
}
export function Query<T>({ load, children }: { load: () => Promise<T>; children: (data: T) => ReactNode }) {
  const query = useQuery(load);
  if (query.loading) return <Loading />;
  if (query.error) return <Failure error={query.error} retry={query.reload} />;
  return <>{children(query.data as T)}</>;
}
