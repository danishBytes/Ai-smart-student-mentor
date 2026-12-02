'use client';
import { Suspense, useEffect, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { ArrowRight, Menu, LogOut, LayoutDashboard, ChartNoAxesCombined, ClipboardCheck, Library, Route, Sparkles, PanelLeftClose, PanelLeftOpen, X, UserRound, Compass, GraduationCap, FileText, LifeBuoy } from 'lucide-react';
import { logout, watchSession, unauthenticatedDestination, type Session } from '@/lib/auth';
import { studentApi } from '@/lib/student-api';

const navigation = [
  { group: 'Overview', items: [{ href: '/dashboard', text: 'Dashboard', icon: LayoutDashboard }] },
  { group: 'Career development', items: [{ href: '/dashboard/profile', text: 'My profile', icon: UserRound }, { href: '/dashboard/careers', text: 'Career explorer', icon: Compass }, { href: '/dashboard/skills', text: 'Careers & skill gaps', icon: ChartNoAxesCombined }] },
  { group: 'Academics', items: [{ href: '/dashboard/academics', text: 'Academic overview', icon: GraduationCap }, { href: '/dashboard/report', text: 'Progress report', icon: FileText }] },
  { group: 'Learning', items: [{ href: '/dashboard/assessments', text: 'Assessments', icon: ClipboardCheck }, { href: '/dashboard/resources', text: 'Learning resources', icon: Library }, { href: '/dashboard/roadmap', text: 'Roadmap & progress', icon: Route }] },
  { group: 'Guidance', items: [{ href: '/dashboard/ai-tutor', text: 'AI Mentor', icon: Sparkles }, { href: '/dashboard/support', text: 'Human support', icon: LifeBuoy }] },
];
/** Institution academic records apply to college learners (and older profiles without a category). */
function navigationFor(learnerType: string | null | undefined) {
  if (!learnerType || learnerType === 'college') return navigation;
  return navigation.map(group => ({ ...group, group: group.group === 'Academics' ? 'Progress' : group.group, items: group.items.filter(item => item.href !== '/dashboard/academics') }));
}
export function DashboardShell({ children }: { children: ReactNode }) {
  const router = useRouter();
  const path = usePathname();
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const [logoutError, setLogoutError] = useState(false);
  const [learnerType, setLearnerType] = useState<string | null>(null);
  const sessionId = session?.id;
  useEffect(() => watchSession(value => {
    setSession(value); setLoading(false);
    if (!value) router.replace(unauthenticatedDestination());
  }), [router]);
  useEffect(() => {
    if (!sessionId) return;
    let active = true;
    studentApi.profile().then(p => { if (active) setLearnerType(p?.learner_type ?? null); }, () => undefined);
    return () => { active = false; };
  }, [sessionId, path]);
  useEffect(() => {
    if (!open) return;
    const previous = document.activeElement as HTMLElement | null;
    const drawer = document.getElementById('student-sidebar');
    const controls = drawer?.querySelectorAll<HTMLElement>('a, button:not(:disabled)');
    controls?.[0]?.focus();
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    function key(event: KeyboardEvent) {
      if (event.key === 'Escape') setOpen(false);
      if (event.key === 'Tab' && controls?.length) {
        const first = controls[0], last = controls[controls.length - 1];
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
    }
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('keydown', key); document.body.style.overflow = originalOverflow; previous?.focus(); };
  }, [open]);
  async function handleLogout() {
    setLeaving(true); setLogoutError(false);
    try { await logout(); router.replace('/'); }
    catch { setLogoutError(true); setLeaving(false); }
  }
  // Keep the Next.js page segment in the tree during prerendering and session
  // checks. Every dashboard page enforces StudentGate before mounting its data.
  if (loading || !session) return <><p role="status" className="sr-only">Loading your dashboard...</p>{children}</>;
  const groups = navigationFor(learnerType);
  const current = groups.flatMap(group => group.items).find(item => item.href === path || (item.href !== '/dashboard' && path.startsWith(item.href + '/')));
  const firstName = session.user.full_name.split(' ')[0];
  const initial = session.user.full_name.slice(0, 1).toUpperCase();
  const isCurrent = (href: string) => path === href || (href !== '/dashboard' && path.startsWith(href + '/'));
  return <div className={`student-app ${collapsed ? 'sidebar-collapsed' : ''}`}>
    <a href="#student-main" className="student-skip">Skip to content</a>
    <aside id="student-sidebar" aria-label="Student workspace" className={`student-sidebar ${open ? 'is-open' : ''}`}>
      <Link href="/dashboard" onClick={() => setOpen(false)} className="student-brand" title="Trialshopy dashboard"><span className="brand-mark"><Sparkles size={18} /></span><span className="nav-label">Trialshopy<span className="brand-caption">Learning space</span></span></Link>
      <button className="mobile-close student-icon-button" aria-label="Close navigation" onClick={() => setOpen(false)}><X size={20} /></button>
      <nav aria-label="Student navigation">{groups.map(group => <div className="nav-group" key={group.group}><p className="nav-group-title">{group.group}</p>{group.items.map(({ href, text, icon: Icon }) => <Link key={href} href={href} title={text} onClick={() => setOpen(false)} aria-current={isCurrent(href) ? 'page' : undefined} className="student-nav-link"><Icon size={18} aria-hidden="true" /><span className="nav-label">{text}</span></Link>)}</div>)}</nav>
      <div className="sidebar-bottom">
        {path !== '/dashboard/ai-tutor' && <div className="mentor-note nav-label"><Sparkles size={18} aria-hidden="true" /><strong>Stuck on something?</strong><p>Your AI Mentor can explain it another way.</p><Link href="/dashboard/ai-tutor" onClick={() => setOpen(false)}>Ask your mentor <ArrowRight size={13} aria-hidden="true" /></Link></div>}
        <button title="Log out" disabled={leaving} onClick={handleLogout} className="student-nav-link"><LogOut size={18} aria-hidden="true" /><span className="nav-label">{leaving ? 'Logging out…' : 'Log out'}</span></button>
        {logoutError && <p role="alert" className="status-error px-2">Could not log out. Please try again.</p>}
        <div className="sidebar-user"><span className="student-avatar" aria-hidden="true">{initial}</span><span><strong>{session.user.full_name}</strong><small>{session.user.email ?? 'Learner'}</small></span></div>
      </div>
    </aside>
    {open && <button tabIndex={-1} aria-label="Close navigation overlay" onClick={() => setOpen(false)} className="student-overlay" />}
    <div className="student-workspace" inert={open ? true : undefined}>
      <header className="student-topbar">
        <div className="flex min-w-0 items-center gap-2"><button aria-label="Open navigation" aria-controls="student-sidebar" aria-expanded={open} onClick={() => setOpen(true)} className="student-icon-button mobile-menu"><Menu size={20} /></button><button aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'} aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)} className="student-icon-button desktop-collapse">{collapsed ? <PanelLeftOpen size={19} /> : <PanelLeftClose size={19} />}</button><span className="topbar-context">Home <span>/</span> <strong>{path === '/dashboard/profile' ? 'My profile' : current?.text ?? 'Assessment'}</strong></span></div>
        <details className="relative" onKeyDown={event => { if (event.key === 'Escape') { event.currentTarget.open = false; event.currentTarget.querySelector('summary')?.focus(); } }}>
          <summary aria-label="Profile menu" className="student-account cursor-pointer"><span className="student-avatar">{initial}</span><span>{firstName}</span></summary>
          <div className="account-menu"><div className="account-menu-head"><strong>{session.user.full_name}</strong><small>{session.user.email}</small></div><Link className="student-nav-link" href="/dashboard/profile"><UserRound size={18} aria-hidden="true" />Edit profile</Link><Link className="student-nav-link" href="/dashboard/support"><LifeBuoy size={18} aria-hidden="true" />Get help</Link><button className="student-nav-link" disabled={leaving} onClick={handleLogout}><LogOut size={18} aria-hidden="true" />{leaving ? 'Logging out…' : 'Log out'}</button>{logoutError && <p role="alert" className="status-error px-2">Could not log out. Please try again.</p>}</div>
        </details>
      </header>
      <main id="student-main" tabIndex={-1} key={session.id} className="student-main">{children}</main>
      <footer className="student-footer">© Trialshopy <span>Small steps, every day.</span></footer>
    </div>
  </div>;
}
export default function DashboardLayout({ children }: { children: ReactNode }) {
  return <Suspense fallback={<p role="status">Loading your dashboard...</p>}><DashboardShell>{children}</DashboardShell></Suspense>;
}
