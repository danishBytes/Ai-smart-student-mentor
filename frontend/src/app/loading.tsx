import { Sparkles } from 'lucide-react';

export default function Loading() {
  return <div role="status" className="boot-screen"><div><span className="brand-mark" aria-hidden="true"><Sparkles size={20} /></span>Loading Trialshopy…</div></div>;
}
