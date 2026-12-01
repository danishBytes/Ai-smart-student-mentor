"use client";
import { useState } from 'react';
import { QrCode, Download, Link2Off } from 'lucide-react';
import { campusApi, downloadReport, type CreatedShareLink } from '@/lib/campus-api';
import type { Roadmap } from '@/lib/student-types';
import { Card, Failure, buttonClass, inputClass, useQuery } from './ui';

const today = () => new Date().toISOString().slice(0, 10);
const inDays = (days: number) => new Date(Date.now() + days * 86400000).toISOString().slice(0, 10);

export function ReviewPlan({ roadmap, refresh }: { roadmap: Roadmap; refresh: () => void }) {
  const [date, setDate] = useState(roadmap.review_on ?? '');
  const [feedback, setFeedback] = useState(roadmap.student_feedback ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  const [saved, setSaved] = useState(false);
  return <Card title="Review date and your feedback"><form className="space-y-3" onSubmit={async e => {
    e.preventDefault(); setBusy(true); setError(undefined); setSaved(false);
    try { await campusApi.setReview(date || null, feedback.trim() || null); setSaved(true); refresh(); } catch (err) { setError(err); } finally { setBusy(false); }
  }}><p className="text-sm">Agree a date to review this plan. On that date, compare your progress report with your baseline and ask for a revised plan or human support if needed.</p>
    <label className="block text-sm font-semibold" htmlFor="review-date">Review date</label>
    <input id="review-date" type="date" className={inputClass + ' max-w-xs'} min={today()} max={inDays(365)} value={date} onChange={e => setDate(e.target.value)} disabled={busy} />
    <label className="block text-sm font-semibold" htmlFor="plan-feedback">Is this plan realistic for you? (optional)</label>
    <textarea id="plan-feedback" className={inputClass} rows={3} maxLength={2000} value={feedback} onChange={e => setFeedback(e.target.value)} placeholder="For example: I can only study one hour on weekdays." disabled={busy} />
    {!!error && <Failure error={error} />}{saved && <p role="status" className="text-emerald-800">Saved.</p>}
    <button className={buttonClass} disabled={busy}>{busy ? 'Saving…' : 'Save review details'}</button>
  </form></Card>;
}

export function ShareRoadmap({ channel = 'web', defaultMinutes = 1440 }: { channel?: 'web' | 'kiosk'; defaultMinutes?: number }) {
  const links = useQuery(campusApi.shareLinks);
  const [minutes, setMinutes] = useState(defaultMinutes);
  const [created, setCreated] = useState<CreatedShareLink>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>();
  async function run(action: () => Promise<unknown>) { setBusy(true); setError(undefined); try { await action(); links.reload(); } catch (e) { setError(e); } finally { setBusy(false); } }
  return <Card id="share" title="Open your roadmap on your phone">
    <p className="text-sm">Create a QR code that opens a read-only copy of this roadmap. It expires automatically, you can revoke it at any time, and it never includes your academic marks or account details.</p>
    <div className="flex flex-wrap items-end gap-3"><label className="text-sm font-semibold">Link valid for<select className={inputClass + ' mt-1'} value={minutes} onChange={e => setMinutes(Number(e.target.value))} disabled={busy}><option value={30}>30 minutes</option><option value={1440}>1 day</option><option value={10080}>7 days</option></select></label><button className={buttonClass + ' inline-flex items-center gap-2'} disabled={busy} onClick={() => run(async () => setCreated(await campusApi.createShareLink(minutes, channel)))}><QrCode size={18} aria-hidden="true" />Create QR code</button><button className={buttonClass + ' inline-flex items-center gap-2'} disabled={busy} onClick={() => run(downloadReport)}><Download size={18} aria-hidden="true" />Download PDF report</button></div>
    {!!error && <Failure error={error} />}
    {created && <div className="share-qr"><div className="qr-image" role="img" aria-label="QR code for your roadmap link" dangerouslySetInnerHTML={{ __html: created.qr_svg }} /><div className="space-y-2 text-sm"><p><strong>Scan with your phone camera.</strong> Valid until {new Date(created.expires_at).toLocaleString()}.</p><p className="break-all text-xs text-slate-600">{created.url}</p><p className="text-xs text-slate-600">{created.notice}</p><button className="underline" onClick={() => { void navigator.clipboard?.writeText(created.url); }}>Copy link</button></div></div>}
    {links.data && links.data.length > 0 && <details><summary className="cursor-pointer text-sm font-semibold">Your links ({links.data.filter(l => l.status === 'active').length} active)</summary><ul className="mt-2 space-y-2 text-sm">{links.data.map(l => <li key={l.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-100 p-2"><span>{l.status} · created {new Date(l.created_at).toLocaleString()} · expires {new Date(l.expires_at).toLocaleString()} · opened {l.access_count}×</span>{l.status === 'active' && <button className="inline-flex items-center gap-1 underline" disabled={busy} onClick={() => run(async () => { await campusApi.revokeShareLink(l.id); if (created?.id === l.id) setCreated(undefined); })}><Link2Off size={15} aria-hidden="true" />Revoke</button>}</li>)}</ul></details>}
  </Card>;
}
