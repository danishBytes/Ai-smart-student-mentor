"use client";
import { withStudentAccess } from '@/components/student/access';
import { useState } from 'react';
import { campusApi } from '@/lib/campus-api';
import { Badge, Card, Heading, Empty, Failure, Loading, buttonClass, inputClass, useQuery } from '@/components/student/ui';

const categories = [
  ['academic', 'Academic support (subjects, revision, exams)'], ['career', 'Career or placement guidance'],
  ['wellbeing', 'Wellbeing or stress'], ['accessibility', 'Accessibility needs'], ['other', 'Something else'],
];
function SupportPage() {
  const query = useQuery(campusApi.referrals);
  const [category, setCategory] = useState('academic');
  const [message, setMessage] = useState('');
  const [share, setShare] = useState(false);
  const [contact, setContact] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [done, setDone] = useState('');
  return <><Heading description="Your AI Mentor supports you, but people make the important calls. Ask a faculty mentor or counsellor for help.">Human support</Heading>
    {category === 'wellbeing' && <div role="note" className="mb-6 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-900"><strong>Need help right now?</strong> If you are in immediate danger or thinking about harming yourself, call emergency services (112) or the Tele-MANAS helpline (14416), and contact your campus counselling service. Requests here are not monitored around the clock.</div>}
    <div className="dashboard-columns"><Card title="Request a human mentor"><form className="space-y-4" onSubmit={async event => {
      event.preventDefault(); setBusy(true); setError(undefined); setDone('');
      try { await campusApi.createReferral({ category, message: message.trim(), share_progress_report: share, preferred_contact: contact.trim() || null }); setMessage(''); setShare(false); setContact(''); setDone('Your request was sent. Staff will contact you.'); query.reload(); }
      catch (e) { setError(e); } finally { setBusy(false); }
    }}>
      <label className="block text-sm font-semibold" htmlFor="ref-category">What do you need help with?</label>
      <select id="ref-category" className={inputClass} value={category} onChange={e => setCategory(e.target.value)} disabled={busy}>{categories.map(([value, text]) => <option key={value} value={value}>{text}</option>)}</select>
      <label className="block text-sm font-semibold" htmlFor="ref-message">Tell us briefly what is happening</label>
      <textarea id="ref-message" className={inputClass} rows={5} minLength={10} maxLength={2000} required value={message} onChange={e => setMessage(e.target.value)} disabled={busy} />
      <label className="block text-sm font-semibold" htmlFor="ref-contact">How should staff contact you? (optional)</label>
      <input id="ref-contact" className={inputClass} maxLength={200} value={contact} onChange={e => setContact(e.target.value)} placeholder="For example: email, or after Tuesday's class" disabled={busy} />
      <label className="flex items-start gap-3 text-sm"><input type="checkbox" className="mt-1" checked={share} onChange={e => setShare(e.target.checked)} disabled={busy} /><span>Share my progress report with the staff member handling this request. Without this, staff see only your message, name and programme. Your AI Mentor conversations are never shared.</span></label>
      {!!error && <Failure error={error} />}{done && <p role="status" className="text-emerald-800">{done}</p>}
      <button className={buttonClass} disabled={busy || message.trim().length < 10}>{busy ? 'Sending…' : 'Send request'}</button>
    </form></Card>
    <Card title="Your requests">{query.loading ? <Loading /> : query.error ? <Failure error={query.error} retry={query.reload} /> : !query.data!.length ? <Empty>You have not asked for human support yet.</Empty> : <ul className="space-y-3">{query.data!.map(r => <li key={r.id} className="rounded-xl border border-purple-100 p-4 text-sm"><div className="flex flex-wrap justify-between gap-2"><strong className="capitalize">{r.category}</strong><Badge status={r.status} /></div><p className="mt-2 whitespace-pre-wrap">{r.message}</p><p className="mt-2 text-xs text-slate-600">Sent {new Date(r.created_at).toLocaleString()}{r.share_progress_report ? ' · progress report shared' : ''}{r.assigned ? ' · a staff member is handling it' : ''}</p>{r.staff_note && <p className="mt-2 rounded-lg bg-purple-50 p-3"><strong>Staff note:</strong> {r.staff_note}</p>}</li>)}</ul>}</Card></div></>;
}

export default withStudentAccess(SupportPage);
